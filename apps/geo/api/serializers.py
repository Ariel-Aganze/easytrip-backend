from rest_framework import serializers

from ..models import City, Country, Currency


class CurrencySerializer(serializers.ModelSerializer):
    class Meta:
        model = Currency
        fields = ["code", "name", "symbol", "decimal_places"]


class CountrySerializer(serializers.ModelSerializer):
    default_currency = serializers.SlugRelatedField(slug_field="code", read_only=True)

    class Meta:
        model = Country
        fields = [
            "code",
            "name",
            "calling_code",
            "default_currency",
            "default_language",
            "payment_networks",
            "vat_rate",
        ]


class CitySerializer(serializers.ModelSerializer):
    country = serializers.SlugRelatedField(slug_field="code", read_only=True)

    class Meta:
        model = City
        fields = ["id", "name", "country", "timezone", "latitude", "longitude"]
