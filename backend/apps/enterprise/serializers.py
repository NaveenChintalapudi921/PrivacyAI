from rest_framework import serializers
from apps.ai_engine.services.policy import validate_policy_rules
from .models import (
    Organization, OrganizationMembership, PrivacyPolicy, PrivacyIncident,
    IncidentNote, TamperEvidentAuditRecord, ComplianceFramework,
    ComplianceEvidence, DocumentCollection, DocumentFolder,
    OrganizationInvitation, DocumentVersion, DocumentTag, DocumentActivity,
)


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ['id', 'name', 'slug', 'profile', 'created_at']
        read_only_fields = ['id', 'created_at']


class MembershipSerializer(serializers.ModelSerializer):
    user_email = serializers.EmailField(source='user.email', read_only=True)
    user_name = serializers.SerializerMethodField()

    class Meta:
        model = OrganizationMembership
        fields = ['id', 'organization', 'user', 'user_email', 'user_name', 'role', 'department', 'is_active', 'created_at']
        read_only_fields = ['id', 'organization', 'user_email', 'user_name', 'created_at']

    def get_user_name(self, obj):
        full = f'{obj.user.first_name} {obj.user.last_name}'.strip()
        return full or obj.user.username or obj.user.email


class PolicySerializer(serializers.ModelSerializer):
    class Meta:
        model = PrivacyPolicy
        fields = ['id', 'organization', 'name', 'description', 'rules', 'active', 'version', 'created_at', 'updated_at']
        read_only_fields = ['id', 'organization', 'version', 'created_at', 'updated_at']

    def validate_rules(self, value):
        try:
            return validate_policy_rules(value)
        except ValueError as exc:
            raise serializers.ValidationError('Policy rules contain unsupported or invalid values.') from exc


class IncidentSerializer(serializers.ModelSerializer):
    class Meta:
        model = PrivacyIncident
        fields = ['id', 'organization', 'title', 'description', 'severity', 'status', 'assignee',
                  'evidence_references', 'created_at', 'updated_at']
        read_only_fields = ['id', 'organization', 'created_at', 'updated_at']


class IncidentNoteSerializer(serializers.ModelSerializer):
    class Meta:
        model = IncidentNote
        fields = ['id', 'incident', 'author', 'note', 'created_at']
        read_only_fields = ['id', 'incident', 'author', 'created_at']


class AuditSerializer(serializers.ModelSerializer):
    class Meta:
        model = TamperEvidentAuditRecord
        fields = ['id', 'organization', 'user', 'event_type', 'resource_reference',
                  'result', 'timestamp', 'previous_hash', 'integrity_hash']
        read_only_fields = fields


class ComplianceFrameworkSerializer(serializers.ModelSerializer):
    class Meta:
        model = ComplianceFramework
        fields = ['id', 'organization', 'name', 'code', 'version', 'active', 'rules']
        read_only_fields = ['id', 'organization']


class ComplianceEvidenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ComplianceEvidence
        fields = ['id', 'organization', 'framework', 'evidence_type', 'resource_reference',
                  'result', 'evidence', 'technical_only', 'created_at']
        read_only_fields = ['id', 'organization', 'created_at']


class CollectionSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentCollection
        fields = ['id', 'organization', 'name', 'description', 'owner', 'created_at']
        read_only_fields = ['id', 'organization', 'owner', 'created_at']


class FolderSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentFolder
        fields = ['id', 'organization', 'collection', 'name', 'parent']
        read_only_fields = ['id', 'organization']


class InvitationSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrganizationInvitation
        fields = ['id', 'organization', 'invited_email', 'role', 'status', 'expires_at', 'accepted_at', 'created_at']
        read_only_fields = ['id', 'organization', 'status', 'expires_at', 'accepted_at', 'created_at']


class DocumentVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentVersion
        fields = ['id', 'organization', 'document', 'version_number', 'checksum', 'metadata', 'created_at']
        read_only_fields = fields


class DocumentTagSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentTag
        fields = ['id', 'organization', 'name']
        read_only_fields = ['id', 'organization']


class DocumentActivitySerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentActivity
        fields = ['id', 'organization', 'document', 'user', 'action', 'metadata', 'created_at']
        read_only_fields = fields
