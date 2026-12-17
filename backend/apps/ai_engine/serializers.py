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
            'id', 'original_filename', 'file_type', 'file_size', 'checksum', 'department',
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


class LLMProviderConfigSerializer(serializers.ModelSerializer):
    api_key = serializers.CharField(write_only=True, required=False, allow_blank=True)
    has_api_key = serializers.BooleanField(read_only=True)

    class Meta:
        from .models import LLMProviderConfig
        model = LLMProviderConfig
        fields = [
            'id', 'organization', 'name', 'provider_type', 'base_url', 'model',
            'api_key', 'has_api_key', 'is_active', 'is_default', 'is_local',
            'capabilities', 'timeout_seconds', 'max_tokens', 'retry_count',
            'fallback_provider_id', 'last_health_status', 'last_health_error',
            'last_health_checked_at', 'created_at', 'updated_at',
        ]
        read_only_fields = [
            'id', 'organization', 'has_api_key', 'last_health_status',
            'last_health_error', 'last_health_checked_at', 'created_at', 'updated_at',
        ]

    def create(self, validated_data):
        raw_key = validated_data.pop('api_key', '')
        instance = super().create(validated_data)
        if raw_key:
            instance.set_api_key(raw_key)
            instance.save(update_fields=['encrypted_api_key'])
        return instance

    def update(self, instance, validated_data):
        raw_key = validated_data.pop('api_key', None)
        instance = super().update(instance, validated_data)
        if raw_key is not None:
            instance.set_api_key(raw_key)
            instance.save(update_fields=['encrypted_api_key'])
        return instance


class LLMUsageRecordSerializer(serializers.ModelSerializer):
    class Meta:
        from .models import LLMUsageRecord
        model = LLMUsageRecord
        fields = [
            'id', 'organization', 'user', 'agent_id', 'provider_config',
            'provider_type', 'model', 'task_name', 'execution_id', 'status',
            'input_tokens', 'output_tokens', 'total_tokens', 'latency_ms',
            'estimated_cost_usd', 'error_category', 'created_at',
        ]
        read_only_fields = fields
