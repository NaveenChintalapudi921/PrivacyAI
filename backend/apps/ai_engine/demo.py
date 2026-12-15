import hashlib
import uuid

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction

from apps.enterprise.models import Organization, OrganizationMembership
from apps.enterprise.services import append_audit_for_user
from .models import AIProcessingJob, ProtectedDocument
from .storage import PrivateStorageError, read_private_file, save_private_upload


DEMO_DOCUMENTS = (
    ('hr', 'demo-hr-employee.txt', 'HR employee record\nName: Avery Example\nEmail: avery.hr@example.test\nBank account: 123456789012\nDepartment: Synthetic Operations\n'),
    ('support', 'demo-customer-support.txt', 'Customer support case SYNTH-002\nName: Morgan Sample\nEmail: morgan.support@example.test\nIssue: Fictional subscription billing question.\n'),
    ('finance', 'demo-finance-invoice.txt', 'Synthetic invoice SYNTH-003\nContact: Casey Fiction\nEmail: casey.finance@example.test\nBank account: 123456789012\nAmount: 1250 demo units\n'),
    ('legal', 'demo-legal-contract.txt', 'Fictional contract excerpt SYNTH-004\nContact: Riley Example\nEmail: riley.legal@example.test\nTerms: Synthetic parties agree to use this document only for privacy testing. Not legal advice.\n'),
    ('privacy', 'demo-privacy-review.txt', 'General privacy review SYNTH-005\nName: Jordan Sample\nEmail: jordan.privacy@example.test\nBank account: 123456789012\nPurpose: Synthetic privacy inspection only.\n'),
)
DEMO_ROLES = {'ORGANIZATION_ADMIN', 'PRIVACY_OFFICER', 'STANDARD_USER', 'SECURITY_ANALYST'}


def demo_document_id(organization, user, code):
    return uuid.uuid5(organization.id, f'privacyshield.synthetic.v1:{user.id}:{code}')


def demo_catalog(organization, user):
    documents = ProtectedDocument.objects.filter(organization=organization, user=user)
    by_id = {document.id: document for document in documents.filter(
        id__in=[demo_document_id(organization, user, code) for code, _, _ in DEMO_DOCUMENTS],
    ).select_related('job', 'analysis')}
    return [
        {'code': code, 'name': name, 'file_type': 'TXT', 'document': by_id.get(demo_document_id(organization, user, code))}
        for code, name, _ in DEMO_DOCUMENTS
    ]


def provision_demo_documents(organization, user):
    for code, name, text in DEMO_DOCUMENTS:
        content = text.encode('utf-8')
        checksum = hashlib.sha256(content).hexdigest()
        with transaction.atomic():
            Organization.objects.select_for_update().get(pk=organization.pk)
            if not OrganizationMembership.objects.filter(
                organization=organization, user=user, user__is_active=True,
                is_active=True, role__in=DEMO_ROLES,
            ).exists():
                raise PermissionError('Active document-upload membership required.')
            document_id = demo_document_id(organization, user, code)
            existing = ProtectedDocument.objects.filter(pk=document_id).first()
            if existing:
                if (
                    existing.user_id != user.id or existing.organization_id != organization.id
                    or existing.checksum != checksum or existing.original_filename != name
                    or hashlib.sha256(read_private_file(existing.original_file_reference, user)).hexdigest() != checksum
                ):
                    raise PrivateStorageError('Existing demo document does not match; no data was overwritten.')
                continue
            upload = SimpleUploadedFile(name, content, content_type='text/plain')
            reference, stored_checksum = save_private_upload(upload, user)
            if stored_checksum != checksum or read_private_file(reference, user) != content:
                raise PrivateStorageError('Demo storage verification failed.')
            job = AIProcessingJob.objects.create(user=user, organization=organization)
            ProtectedDocument.objects.create(
                id=document_id, user=user, organization=organization, job=job,
                original_file_reference=reference, original_filename=name,
                file_type='TXT', file_size=len(content), checksum=checksum,
            )
            append_audit_for_user(user, organization, 'DEMO_DOCUMENT_CREATED', f'document:{document_id}', 'SUCCESS')
