import unittest
from decimal import Decimal
from unittest.mock import Mock

import requests
from bs4 import BeautifulSoup

from collector.scanners.common import ScanError, fetch_catalog, next_page, price_decimal
from collector.scanners.krajen import parse_page as krajen_page
from collector.scanners.smyk import parse_page as smyk_page, product_key

BASE = "https://www.smyk.com/pl/pl/marka/hot-wheels/wszystkie-produkty.html"


def smyk_html(product_id="123", following=False, image='<img src="placeholder.gif" data-src="https://img.smyk.com/porsche.jpg">'):
    pagination = ('<a href="?p=2">2</a>' if following else
                  '<li class="pagination__next disabled"><a aria-disabled="true">następna</a></li>')
    return f'''<div class="complex-product">
        <a href="/pl/pl/p/porsche-i{product_id}" title="Hot Wheels Porsche 911"></a>
        <div class="complex-product__price">79,99 zł <del>99,99 zł</del></div>
        {image}
        </div>{pagination}'''


def response(markup, url=BASE):
    return Mock(content=markup.encode(), url=url, raise_for_status=Mock())


class SmykTests(unittest.TestCase):
    def test_name_current_price_lazy_image_and_next_page(self):
        page = smyk_page(BeautifulSoup(smyk_html(following=True), "html.parser"), BASE)
        item = page.products[0]
        self.assertEqual(item.external_id, "123")
        self.assertEqual(item.name, "Hot Wheels Porsche 911")
        self.assertEqual(item.price, Decimal("79.99"))
        self.assertEqual(item.image_url, "https://img.smyk.com/porsche.jpg")
        self.assertEqual(page.next_url, BASE + "?p=2")

    def test_reads_direct_and_responsive_product_images(self):
        image_url = "https://img.smyk.com/porsche.jpg"
        for image in (
            f'<img src="{image_url}">',
            f'<img src="placeholder.gif" srcset="{image_url} 390w, https://img.smyk.com/large.jpg 780w">',
            f'<picture><source srcset="{image_url} 390w"><img src="data:image/gif;base64,AAAA"></picture>',
        ):
            with self.subTest(image=image):
                page = smyk_page(BeautifulSoup(smyk_html(image=image), "html.parser"), BASE)
                self.assertEqual(page.products[0].image_url, image_url)

    def test_store_placeholder_is_ignored(self):
        image = '<img src="/assets/product-placeholder.svg" data-src="data:image/gif;base64,AAAA">'
        page = smyk_page(BeautifulSoup(smyk_html(image=image), "html.parser"), BASE)
        self.assertEqual(page.products[0].image_url, "")

    def test_id_survives_product_slug_change(self):
        self.assertEqual(product_key("/pl/pl/p/stara-nazwa-i123"), product_key("/pl/pl/p/nowa-nazwa-i123"))

    def test_clothing_sizes_are_grouped_but_cars_are_not(self):
        self.assertEqual(product_key("/p/bluzka-iCLCB123-00/i111"), product_key("/p/bluzka-iCLCB123-00/i222"))
        self.assertNotEqual(product_key("/p/auto-i111"), product_key("/p/auto-i222"))

    def test_bad_card_aborts(self):
        with self.assertRaises(ScanError):
            smyk_page(BeautifulSoup('<div class="complex-product">brak linku</div>', "html.parser"), BASE)

    def test_full_page_without_pagination_is_not_silently_accepted(self):
        markup = "".join(smyk_html(str(index)) for index in range(36))
        soup = BeautifulSoup(markup, "html.parser")
        for control in soup.select(".pagination__next"):
            control.decompose()
        with self.assertRaises(ScanError):
            smyk_page(soup, BASE)

    def test_full_last_page_with_disabled_next_is_accepted(self):
        markup = "".join(smyk_html(str(index)) for index in range(36))
        page = smyk_page(BeautifulSoup(markup, "html.parser"), BASE)
        self.assertEqual(len(page.products), 36)
        self.assertIsNone(page.next_url)

    def test_short_page_without_proof_of_end_is_rejected(self):
        soup = BeautifulSoup(smyk_html(), "html.parser")
        soup.select_one(".pagination__next").decompose()
        with self.assertRaises(ScanError):
            smyk_page(soup, BASE)

    def test_single_page_confirmed_by_total(self):
        soup = BeautifulSoup(smyk_html() + '<div class="grid__headline--find"><span>1 produkt</span></div>', "html.parser")
        soup.select_one(".pagination__next").decompose()
        self.assertEqual(len(smyk_page(soup, BASE).products), 1)

    def test_missing_price_is_not_zero(self):
        markup = smyk_html().replace('class="complex-product__price"', 'class="other"')
        page = smyk_page(BeautifulSoup(markup, "html.parser"), BASE)
        self.assertIsNone(page.products[0].price)

    def test_external_product_link_is_rejected(self):
        markup = smyk_html().replace('/pl/pl/p/porsche-i123', 'https://example.org/pl/pl/p/porsche-i123')
        with self.assertRaises(ScanError):
            smyk_page(BeautifulSoup(markup, "html.parser"), BASE)


class FetchTests(unittest.TestCase):
    def setUp(self):
        self.session = Mock(headers={})

    def test_complete_two_page_catalog(self):
        self.session.get.side_effect = [response(smyk_html(following=True)), response(smyk_html("456"), BASE + "?p=2")]
        products = fetch_catalog(BASE, smyk_page, session=self.session, delay=0)
        self.assertEqual({item.external_id for item in products}, {"123", "456"})

    def test_second_page_failure_does_not_return_partial_catalog(self):
        self.session.get.side_effect = [response(smyk_html(following=True)), requests.Timeout("timeout")]
        with self.assertRaises(ScanError):
            fetch_catalog(BASE, smyk_page, session=self.session, delay=0)

    def test_http_error_is_failure(self):
        broken = response("Service unavailable")
        broken.raise_for_status.side_effect = requests.HTTPError("503")
        self.session.get.return_value = broken
        with self.assertRaises(ScanError):
            fetch_catalog(BASE, smyk_page, session=self.session, delay=0)

    def test_html_without_products_is_failure(self):
        self.session.get.return_value = response("<html>Przerwa techniczna</html>")
        with self.assertRaises(ScanError):
            fetch_catalog(BASE, smyk_page, session=self.session, delay=0)

    def test_repeated_catalog_page_is_failure(self):
        self.session.get.side_effect = [response(smyk_html(following=True)), response(smyk_html(), BASE + "?p=2")]
        with self.assertRaises(ScanError):
            fetch_catalog(BASE, smyk_page, session=self.session, delay=0)

    def test_page_limit_is_failure(self):
        self.session.get.return_value = response(smyk_html(following=True))
        with self.assertRaises(ScanError):
            fetch_catalog(BASE, smyk_page, session=self.session, delay=0, max_pages=1)

    def test_clothing_variants_deduplicated(self):
        markup = smyk_html().replace("porsche-i123", "bluzka-iCLCB123-00/i111")
        markup += smyk_html().replace("porsche-i123", "bluzka-iCLCB123-00/i222")
        self.session.get.return_value = response(markup)
        self.assertEqual(len(fetch_catalog(BASE, smyk_page, session=self.session)), 1)


class CommonTests(unittest.TestCase):
    def test_polish_price(self):
        self.assertEqual(price_decimal("1\u00a0234,50"), Decimal("1234.50"))

    def test_invalid_prices_rejected(self):
        for value in ("NaN", "Infinity", "-1", "abc", "100000000"):
            with self.subTest(value=value), self.assertRaises(ScanError):
                price_decimal(value)

    def test_pagination_cannot_skip_a_page(self):
        with self.assertRaises(ScanError):
            next_page(BeautifulSoup('<a href="?p=3">3</a>', "html.parser"), BASE, "p")


class KrajenTests(unittest.TestCase):
    base = "https://krajen.pl/kategoria-produktu/hot-wheels/"
    card = """
        <ul class="products">
          <li class="product type-product post-123">
            <a class="woocommerce-LoopProduct-link woocommerce-loop-product__link"
               href="/modele/hot-wheels/hot-wheels-premium/porsche/?ref=katalog">
              <img src="/placeholder.gif" data-src="/wp-content/uploads/porsche.jpg">
              <h2 class="woocommerce-loop-product__title">Hot Wheels Porsche 911</h2>
            </a>
            <span class="price">
              <del><span class="amount">79,99 zł</span></del>
              <ins><span class="amount">59,99 zł</span></ins>
            </span>
          </li>
        </ul>
    """

    def test_product_uses_current_price_and_stable_id(self):
        page = krajen_page(BeautifulSoup(self.card, "html.parser"), self.base)
        product = page.products[0]
        self.assertEqual(product.external_id, "123")
        self.assertEqual(product.name, "Hot Wheels Porsche 911")
        self.assertEqual(product.price, Decimal("59.99"))
        self.assertEqual(product.url, "https://krajen.pl/modele/hot-wheels/hot-wheels-premium/porsche/")
        self.assertEqual(product.image_url, "https://krajen.pl/wp-content/uploads/porsche.jpg")

    def test_catalog_follows_numeric_pages(self):
        second = self.base + "page/2/"
        session = Mock(headers={})
        session.get.side_effect = [
            response(f'{self.card}<a href="{second}">2</a>', self.base),
            response(self.card.replace("post-123", "post-456").replace("porsche/", "ferrari/"), second),
        ]
        products = fetch_catalog(self.base, krajen_page, session=session, delay=0)
        self.assertEqual([product.external_id for product in products], ["123", "456"])

    def test_pagination_cannot_skip_a_page(self):
        soup = BeautifulSoup(f'{self.card}<a href="{self.base}page/3/">3</a>', "html.parser")
        with self.assertRaises(ScanError):
            krajen_page(soup, self.base)


if __name__ == "__main__":
    unittest.main()
