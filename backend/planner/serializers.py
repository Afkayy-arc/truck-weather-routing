from datetime import datetime

from rest_framework import serializers

from .service import Trip


class PlaceSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=18, max_value=72)
    lon = serializers.FloatField(min_value=-168, max_value=-52)


class PlanSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure = serializers.RegexField(r"^\d{4}-\d\d-\d\dT\d\d:\d\d$", help_text="Local time at the origin")
    load_lb = serializers.FloatField(min_value=0, max_value=80_000)
    interval_mi = serializers.ChoiceField([10, 25, 50], default=25)

    def validate_departure(self, value: str) -> datetime:
        try:
            return datetime.strptime(value, "%Y-%m-%dT%H:%M")
        except ValueError as error:
            raise serializers.ValidationError("Enter a real date and time.") from error

    def trip(self) -> Trip:
        data = self.validated_data
        origin, destination = (tuple(data[k][axis] for axis in ("lat", "lon")) for k in ("origin", "destination"))
        return Trip(origin, destination, data["departure"], data["load_lb"], data["interval_mi"])
