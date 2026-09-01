from rest_framework import serializers


class KpiSerializer(serializers.Serializer):
    key = serializers.CharField()
    label = serializers.CharField()
    #: Counts are ints, money and rates are strings, an unavailable rate is null.
    value = serializers.CharField(allow_null=True)
    unit = serializers.CharField()
    module = serializers.CharField()
    note = serializers.CharField()
    #: ★ Set instead of a misleading zero when the figure cannot be computed.
    unavailable = serializers.CharField()


class DashboardSerializer(serializers.Serializer):
    date_from = serializers.DateField()
    date_to = serializers.DateField()
    academic_year = serializers.CharField()
    kpis = KpiSerializer(many=True)


class TrendPointSerializer(serializers.Serializer):
    month = serializers.CharField()
    start = serializers.DateField()
    end = serializers.DateField()


class TrendSerializer(serializers.Serializer):
    series = serializers.CharField()
    label = serializers.CharField()
    measures = serializers.ListField(child=serializers.CharField())
    date_from = serializers.DateField()
    date_to = serializers.DateField()
    #: Each point carries `month`, `start`, `end` plus the series' own measures.
    points = serializers.ListField(child=serializers.DictField())
    months = serializers.IntegerField()


class SeriesSerializer(serializers.Serializer):
    key = serializers.CharField()
    label = serializers.CharField()
    module = serializers.CharField()
    measures = serializers.ListField(child=serializers.CharField())


class InsightRowSerializer(serializers.Serializer):
    learner = serializers.CharField()
    admission_no = serializers.CharField()
    class_section = serializers.CharField()
    attendance_rate = serializers.CharField()
    average_score = serializers.CharField()
    results_counted = serializers.IntegerField()
    days_counted = serializers.IntegerField()


class AttendanceVsPerformanceSerializer(serializers.Serializer):
    date_from = serializers.DateField()
    date_to = serializers.DateField()
    academic_year = serializers.CharField()
    class_section = serializers.CharField(allow_null=True)
    rows = InsightRowSerializer(many=True)
    sample = serializers.IntegerField()
    minimum_sample = serializers.IntegerField()
    #: ★ False when the sample is too small to support the claim.
    reportable = serializers.BooleanField()
    coefficient = serializers.CharField(allow_null=True)
    interpretation = serializers.CharField()
    mean_attendance = serializers.CharField(allow_null=True)
    mean_score = serializers.CharField(allow_null=True)
    excluded_note = serializers.CharField()
