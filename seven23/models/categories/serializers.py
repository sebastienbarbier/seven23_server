"""
    Serializer for Categories module
"""
from rest_framework import serializers
from seven23.models.accounts.models import Account
from seven23.models.categories.models import Category

from seven23.api.permissions import restrict_ledger_fields, validate_ledger_target
from seven23.bulk import BulkListSerializer, BulkSerializerMixin

class CategorySerializer(BulkSerializerMixin, serializers.HyperlinkedModelSerializer):
    """
        Serialize Category model
    """
    account = serializers.PrimaryKeyRelatedField(queryset=Account.objects.none(), required=True)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        restrict_ledger_fields(self)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        return validate_ledger_target(self, attrs)

    class Meta:
        model = Category
        list_serializer_class = BulkListSerializer
        fields = ('id', 'account', 'blob', 'active', 'last_edited', 'deleted')