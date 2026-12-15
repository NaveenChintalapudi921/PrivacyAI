from django.contrib import admin
from .models import (
    Organization, OrganizationMembership, PrivacyPolicy, PolicyVersion,
    PolicyEvaluation, PrivacyIncident, IncidentNote, TamperEvidentAuditRecord,
    ComplianceFramework, ComplianceEvidence, DocumentCollection, DocumentFolder,
)

admin.site.register(Organization)
admin.site.register(OrganizationMembership)
admin.site.register(PrivacyPolicy)
admin.site.register(PolicyVersion)
admin.site.register(PolicyEvaluation)
admin.site.register(PrivacyIncident)
admin.site.register(IncidentNote)
admin.site.register(TamperEvidentAuditRecord)
admin.site.register(ComplianceFramework)
admin.site.register(ComplianceEvidence)
admin.site.register(DocumentCollection)
admin.site.register(DocumentFolder)
