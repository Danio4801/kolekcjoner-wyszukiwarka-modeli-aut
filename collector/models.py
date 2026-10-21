from django.conf import settings
from django.db import models
from django.utils import timezone


class Manufacturer(models.Model):
    name = models.CharField("nazwa", max_length=80, unique=True)
    slug = models.SlugField(unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Store(models.Model):
    name = models.CharField("nazwa", max_length=80, unique=True)
    slug = models.SlugField(unique=True)
    url = models.URLField()

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Source(models.Model):
    store = models.ForeignKey(Store, on_delete=models.PROTECT)
    manufacturer = models.ForeignKey(Manufacturer, on_delete=models.PROTECT)
    url = models.URLField(max_length=500)
    enabled = models.BooleanField(default=True)
    note = models.CharField(max_length=250, blank=True)
    last_success = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["store", "manufacturer"], name="one_source_per_store_manufacturer"
        )]

    def __str__(self):
        return f"{self.store} / {self.manufacturer}"


class Product(models.Model):
    source = models.ForeignKey(Source, on_delete=models.PROTECT, related_name="products")
    external_id = models.CharField(max_length=300)
    name = models.CharField(max_length=500)
    search_name = models.CharField(max_length=500, editable=False)
    price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    url = models.URLField(max_length=1000)
    image_url = models.URLField(max_length=1000, blank=True)
    first_seen = models.DateTimeField(default=timezone.now, db_index=True)
    last_seen = models.DateTimeField(default=timezone.now)
    in_catalog = models.BooleanField(default=True)
    is_baseline = models.BooleanField(default=False)

    class Meta:
        ordering = ["-first_seen", "name", "pk"]
        constraints = [models.UniqueConstraint(
            fields=["source", "external_id"], name="unique_store_product"
        )]

    def save(self, *args, **kwargs):
        self.search_name = self.name.casefold()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Preference(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    manufacturers = models.ManyToManyField(Manufacturer, blank=True)
    stores = models.ManyToManyField(Store, blank=True)
    keywords = models.CharField(max_length=500, blank=True)
    email_enabled = models.BooleanField(default=False)
    last_visit = models.DateTimeField(null=True, blank=True)

    @property
    def keyword_list(self):
        frazy = [fraza.strip().casefold() for fraza in self.keywords.split(",")]
        return [fraza for fraza in frazy if fraza]


class Scan(models.Model):
    source = models.ForeignKey(Source, on_delete=models.CASCADE)
    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)
    success = models.BooleanField(default=False)
    product_count = models.PositiveIntegerField(default=0)
    new_count = models.PositiveIntegerField(default=0)
    error = models.TextField(blank=True)

    class Meta:
        ordering = ["-started_at"]


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    created_at = models.DateTimeField(default=timezone.now)
    rendered_at = models.DateTimeField(null=True, blank=True)
    subject = models.CharField(max_length=250)
    body = models.TextField()

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(
            fields=["user", "product"], name="one_notification_per_user_product"
        )]
