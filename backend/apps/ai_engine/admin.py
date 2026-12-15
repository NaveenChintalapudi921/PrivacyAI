from django.contrib import admin
from .models import AIProcessingJob, ProtectedDocument, SensitiveFinding, PrivacyAnalysis, ProcessingAttempt


admin.site.register(AIProcessingJob)
admin.site.register(ProtectedDocument)
admin.site.register(SensitiveFinding)
admin.site.register(PrivacyAnalysis)
admin.site.register(ProcessingAttempt)
