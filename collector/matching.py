from django.db.models import Q

from .models import Product


def observed_products(preferencje):
    smyk_hot_wheels = Q(source__store__slug="smyk", source__manufacturer__slug="hot-wheels")
    towary_licencyjne = Q(search_name__contains=", hot wheels,") & ~Q(search_name__startswith="hot wheels")
    ksiazki = (
        Q(search_name__startswith="hot wheels.")
        | Q(search_name__startswith="hot wheels™.")
        | Q(search_name__startswith="hot wheels na start.")
    )
    matchbox_w_innej_marce = Q(
        source__manufacturer__slug__in=("hot-wheels", "bburago"),
        search_name__contains="matchbox",
    )
    return (
        Product.objects.filter(
            in_catalog=True,
            source__manufacturer__in=preferencje.manufacturers.all(),
            source__store__in=preferencje.stores.all(),
        )
        .exclude(matchbox_w_innej_marce)
        .exclude(smyk_hot_wheels & (towary_licencyjne | ksiazki))
        .select_related("source__store", "source__manufacturer")
    )


def filtr_fraz(frazy):
    filtr = Q()
    for fraza in frazy:
        filtr |= Q(search_name__contains=fraza)
    return filtr


def matching_products(preferencje):
    return observed_products(preferencje).filter(filtr_fraz(preferencje.keyword_list))


def listy_produktow(preferencje, frazy, od_kiedy):
    obserwowane = observed_products(preferencje)
    filtr = filtr_fraz(frazy)
    pasujace = obserwowane.filter(filtr) if frazy else obserwowane.none()
    pozostale = obserwowane.exclude(filtr)
    nowosci = Q(first_seen__gt=od_kiedy, is_baseline=False)
    return {
        "wanted": pasujace,
        "other": pozostale,
        "new-wanted": pasujace.filter(nowosci),
        "new-other": pozostale.filter(nowosci),
    }
