from rest_framework import serializers
from .models import AIProcessingJob, ProtectedDocument, PrivacyAnalysis


class ProviderStatusSerializer(serializers.Serializer):
    provider = serializers.CharField()
    model_name = serializers.CharField()
    available = serializers.BooleanField()
    classification = serializers.CharField()
    error = serializers.CharField(allow_null=True)


class ProtectedDocumentSerializer(serializers.ModelSerializer):
    job_id = serializers.UUIDField(read_only=True)
    job_status = serializers.CharField(source='job.status', read_only=True)
    risk_level = serializers.CharField(source='analysis.risk_level', read_only=True, default=None)
    verification_status = serializers.CharField(source='analysis.verification_status', read_only=True, default=None)
    report_created_at = serializers.DateTimeField(source='analysis.created_at', read_only=True, default=None)
    detected_categories = serializers.DictField(source='analysis.findings_summary', read_only=True, default=None)

    class Meta:
        model = ProtectedDocument
        fields = [
            'id', 'original_filename', 'file_type', 'file_size', 'checksum',
            'collection', 'folder', 'created_at', 'job_id', 'job_status',
            'risk_level', 'verification_status', 'report_created_at', 'detected_categories',
        ]
        read_only_fields = fields


class AIProcessingJobSerializer(serializers.ModelSerializer):
    document_id = serializers.UUIDField(write_only=True)

    class Meta:
        model = AIProcessingJob
        fields = ['id', 'status', 'provider', 'model_name', 'privacy_mode', 'external_processing_consent',
                  'consent_timestamp', 'consent_version', 'progress_stage', 'error_code',
                  'created_at', 'started_at', 'completed_at', 'document_id']
        read_only_fields = ['id', 'status', 'consent_timestamp', 'progress_stage', 'error_code',
                            'created_at', 'started_at', 'completed_at']

    def validate_document_id(self, value):
        request = self.context['request']
        try:
            document = ProtectedDocument.objects.get(id=value, user=request.user)
        except ProtectedDocument.DoesNotExist:
            raise serializers.ValidationError('Document not found.')
        return value
