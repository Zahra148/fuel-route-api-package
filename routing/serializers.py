from rest_framework import serializers


class RoutePlanRequestSerializer(serializers.Serializer):
    """
    Accepts either free-text addresses (which get geocoded) or raw
    coordinates (which skip geocoding entirely -- the "one call ideal" path,
    since only the directions call is then needed).
    """
    start = serializers.CharField(required=False, allow_blank=False, trim_whitespace=True)
    finish = serializers.CharField(required=False, allow_blank=False, trim_whitespace=True)

    start_lat = serializers.FloatField(required=False)
    start_lng = serializers.FloatField(required=False)
    finish_lat = serializers.FloatField(required=False)
    finish_lng = serializers.FloatField(required=False)

    vehicle_range_miles = serializers.FloatField(required=False, min_value=1)
    mpg = serializers.FloatField(required=False, min_value=0.1)

    def validate(self, attrs):
        has_start_text = bool(attrs.get("start"))
        has_start_coords = "start_lat" in attrs and "start_lng" in attrs
        has_finish_text = bool(attrs.get("finish"))
        has_finish_coords = "finish_lat" in attrs and "finish_lng" in attrs

        if not has_start_text and not has_start_coords:
            raise serializers.ValidationError(
                {"start": "Provide either 'start' (address text) or 'start_lat'/'start_lng'."}
            )
        if not has_finish_text and not has_finish_coords:
            raise serializers.ValidationError(
                {"finish": "Provide either 'finish' (address text) or 'finish_lat'/'finish_lng'."}
            )
        return attrs
