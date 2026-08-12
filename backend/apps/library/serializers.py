from rest_framework import serializers

from apps.library.models import Book, LibraryMember, LibrarySettings, Loan

MONEY = {"max_digits": 18, "decimal_places": 4}


class BookSerializer(serializers.ModelSerializer):
    subject_name = serializers.CharField(
        source="subject.name", read_only=True, default=None
    )
    #: Derived, never stored — legacy kept `available varchar(10)` beside `qty`.
    copies_on_loan = serializers.IntegerField(read_only=True)
    copies_available = serializers.IntegerField(read_only=True)

    class Meta:
        model = Book
        fields = (
            "id", "accession_no", "title", "author", "publisher", "isbn",
            "subject", "subject_name", "rack", "published_on", "unit_cost",
            "total_copies", "description", "is_active", "copies_on_loan",
            "copies_available",
        )


class LibraryMemberSerializer(serializers.ModelSerializer):
    name = serializers.CharField(read_only=True)
    kind = serializers.CharField(read_only=True)
    books_on_loan = serializers.IntegerField(read_only=True)

    class Meta:
        model = LibraryMember
        fields = (
            "id", "card_no", "learner", "staff", "name", "kind",
            "borrowing_limit", "joined_on", "status", "note", "books_on_loan",
        )

    def validate(self, attrs):
        learner = attrs.get("learner", getattr(self.instance, "learner", None))
        staff = attrs.get("staff", getattr(self.instance, "staff", None))
        if bool(learner) == bool(staff):
            raise serializers.ValidationError(
                {"learner": [
                    "A member is a learner or a staff member — exactly one."
                ]}
            )
        return attrs


class LoanSerializer(serializers.ModelSerializer):
    book_title = serializers.CharField(source="book.title", read_only=True)
    accession_no = serializers.CharField(source="book.accession_no", read_only=True)
    member_name = serializers.CharField(source="member.name", read_only=True)
    card_no = serializers.CharField(source="member.card_no", read_only=True)
    days_overdue = serializers.SerializerMethodField()
    is_overdue = serializers.BooleanField(read_only=True)

    class Meta:
        model = Loan
        fields = (
            "id", "book", "book_title", "accession_no", "member", "member_name",
            "card_no", "issued_on", "due_on", "returned_on", "renewals", "fine",
            "fine_waived", "is_lost", "note", "days_overdue", "is_overdue",
        )
        # Dates and fines are set by the service. `due_on` in particular is
        # never overwritten by a return — which is the whole point.
        read_only_fields = (
            "issued_on", "due_on", "returned_on", "renewals", "fine",
            "fine_waived", "is_lost",
        )

    def get_days_overdue(self, obj) -> int:
        return obj.days_overdue()


class IssueBookSerializer(serializers.Serializer):
    book = serializers.IntegerField()
    member = serializers.IntegerField()
    issued_on = serializers.DateField(required=False)
    #: Omit to use the library's loan period.
    due_on = serializers.DateField(required=False, allow_null=True)


class ReturnBookSerializer(serializers.Serializer):
    returned_on = serializers.DateField(required=False)
    waive_fine = serializers.BooleanField(default=False)
    note = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=250
    )


class LibrarySettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = LibrarySettings
        fields = (
            "loan_period_days", "fine_per_day", "max_fine_per_loan",
            "renewals_allowed", "updated_at",
        )
        read_only_fields = ("updated_at",)


class OverdueRowSerializer(serializers.Serializer):
    loan = serializers.IntegerField()
    book = serializers.CharField()
    accession_no = serializers.CharField()
    member = serializers.CharField()
    card_no = serializers.CharField()
    kind = serializers.CharField()
    issued_on = serializers.DateField()
    due_on = serializers.DateField()
    days_overdue = serializers.IntegerField()
    fine = serializers.CharField()


class CatalogueRowSerializer(serializers.Serializer):
    book = serializers.IntegerField()
    accession_no = serializers.CharField()
    title = serializers.CharField()
    author = serializers.CharField()
    subject = serializers.CharField(allow_null=True)
    rack = serializers.CharField()
    total_copies = serializers.IntegerField()
    on_loan = serializers.IntegerField()
    available = serializers.IntegerField()
