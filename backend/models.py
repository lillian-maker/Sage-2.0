import uuid

from django.conf import settings
from django.db import models, transaction


class BillingAccount(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=10, choices=[('personal', 'personal'), ('business', 'business')])
    name = models.CharField(max_length=120)
    personal_owner = models.OneToOneField(settings.AUTH_USER_MODEL, null=True,
                                         on_delete=models.PROTECT, related_name='personal_account')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=(
            models.Q(kind='personal', personal_owner__isnull=False) |
            models.Q(kind='business', personal_owner__isnull=True)), name='billing_account_owner_kind')]


def _invalidate_membership_invitations(before):
    """Persist lost invitation authority so later promotion cannot revive it."""
    from .commerce.models import BusinessInvitation
    current = {row['id']:row for row in Membership.objects.filter(pk__in=before).values('id', 'role', 'is_active')}
    for pk, old in before.items():
        row = current.get(pk)
        if not row or not old['is_active'] or old['role'] not in ('owner', 'billing_admin'):
            continue
        invitations = BusinessInvitation.objects.filter(creator_id=pk, state='pending')
        if not row['is_active'] or row['role'] not in ('owner', 'billing_admin'):
            invitations.update(state='invalidated')
        elif old['role'] == 'owner' and row['role'] != 'owner':
            invitations.filter(role='billing_admin').update(state='invalidated')


class MembershipQuerySet(models.QuerySet):
    def update(self, **kwargs):
        if not {'role', 'is_active'}.intersection(kwargs):
            return super().update(**kwargs)
        with transaction.atomic():
            accounts = list(self.values_list('account_id', flat=True))
            list(BillingAccount.objects.filter(pk__in=accounts).order_by('pk').select_for_update())
            before = {row['id']:row for row in self.values('id', 'role', 'is_active')}
            result = super().update(**kwargs)
            _invalidate_membership_invitations(before)
            return result


class Membership(models.Model):
    objects = MembershipQuerySet.as_manager()
    account = models.ForeignKey(BillingAccount, on_delete=models.PROTECT)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    role = models.CharField(max_length=20, choices=[('owner', 'owner'),
                           ('billing_admin', 'billing_admin'), ('member', 'member')])
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['account', 'user'], name='billing_membership_unique')]

    def save(self, *args, **kwargs):
        if self._state.adding or (kwargs.get('update_fields') is not None and
                not {'role', 'is_active'}.intersection(kwargs['update_fields'])):
            return super().save(*args, **kwargs)
        with transaction.atomic():
            BillingAccount.objects.select_for_update().get(pk=self.account_id)
            before = {row['id']:row for row in type(self).objects.filter(pk=self.pk).values('id', 'role', 'is_active')}
            result = super().save(*args, **kwargs)
            _invalidate_membership_invitations(before)
            return result


class LoginIdentity(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    method = models.CharField(max_length=10)
    identifier = models.CharField(max_length=255)
    # Google assertion metadata, never an original email login/recovery identity.
    provider_email = models.EmailField(max_length=254, blank=True)
    verified_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['method', 'identifier'], name='verified_identity_unique')]


class ExternalIdentity(models.Model):
    """Verified external IdP subject mapped to one Django user.

    This is a deletable credential mapping, not a business fact. It must not be
    copied into audit events, BusinessMatter/AuthorityEvidence, logs or exports.
    """
    issuer = models.CharField(max_length=512)
    subject = models.CharField(max_length=255)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    linked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['issuer', 'subject'], name='external_identity_unique')]
        indexes = [models.Index(fields=['user'], name='external_identity_user_idx')]


class LoginChallenge(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    purpose = models.CharField(max_length=20, default='login',
        choices=[('login', 'login'), ('password_reset', 'password_reset'), ('registration', 'registration'),
            ('google_bind','google_bind'), ('business_sensitive','business_sensitive'), ('phone_binding','phone_binding')])
    account = models.ForeignKey(BillingAccount, null=True, on_delete=models.PROTECT, related_name='+')
    password_user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True,
        on_delete=models.SET_NULL, related_name='+')
    method = models.CharField(max_length=10)
    identifier = models.CharField(max_length=254)
    code_digest = models.CharField(max_length=64)
    session_digest = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    delivered = models.BooleanField(default=False)
    consumed_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    password_hash = models.CharField(max_length=128, blank=True)


class AuthThrottle(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    window_at = models.DateTimeField()
    last_at = models.DateTimeField()
    count = models.PositiveIntegerField(default=0)


class AuthFlow(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    method = models.CharField(max_length=10, default='email')
    purpose = models.CharField(max_length=16, choices=[('registration', 'registration'),
        ('login', 'login'), ('recovery', 'recovery'), ('google', 'google')])
    stage = models.CharField(max_length=12, default='captcha')
    identifier = models.CharField(max_length=254)
    session_digest = models.CharField(max_length=64, db_index=True)
    password_hash = models.CharField(max_length=128, blank=True)
    first_name = models.CharField(max_length=150, blank=True)
    last_name = models.CharField(max_length=150, blank=True)
    agreement_version = models.CharField(max_length=128, blank=True)
    agreement_accepted_at = models.DateTimeField(null=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    challenge = models.OneToOneField(LoginChallenge, null=True, on_delete=models.SET_NULL)
    captcha_digest = models.CharField(max_length=64, null=True, unique=True)
    google_state_digest = models.CharField(max_length=64, null=True, unique=True)
    google_nonce_digest = models.CharField(max_length=64, blank=True)
    google_claim = models.CharField(max_length=64, blank=True)
    google_sub = models.CharField(max_length=255, blank=True)
    original_identity = models.ForeignKey(LoginIdentity, null=True, on_delete=models.SET_NULL)
    return_to = models.CharField(max_length=2048, blank=True)
    language = models.CharField(max_length=2, default='zh')
    google_intent = models.CharField(max_length=8, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)


class InvitationCodeQuerySet(models.QuerySet):
    def update(self, **kwargs):
        if set(kwargs) - {'is_active'}:
            raise ValueError('IMMUTABLE_INVITATION_MAPPING')
        return super().update(**kwargs)

    def delete(self):
        raise ValueError('IMMUTABLE_INVITATION_MAPPING')

    def bulk_update(self, objs, fields, batch_size=None):
        if set(fields) - {'is_active'}:
            raise ValueError('IMMUTABLE_INVITATION_MAPPING')
        return super().bulk_update(objs, fields, batch_size)

    def bulk_create(self, *args, **kwargs):
        # The narrow importer validates and writes each permanently owned code.
        raise ValueError('IMMUTABLE_INVITATION_MAPPING')


class InvitationCode(models.Model):
    objects = InvitationCodeQuerySet.as_manager()
    code = models.CharField(max_length=16, primary_key=True)
    blogger = models.CharField(max_length=160)
    is_active = models.BooleanField(default=True)

    class Meta:
        default_permissions = ()
        constraints = [models.CheckConstraint(condition=models.Q(code__regex=r'^[A-Z0-9]{6,16}$'),
                                               name='invitation_code_ascii')]

    def save(self, *args, **kwargs):
        from .invitations import normalize_code
        self.code = normalize_code(self.code)
        if not self.code or not isinstance(self.blogger, str) or not self.blogger.strip() or len(self.blogger) > 160:
            raise ValueError('INVALID_INVITATION_MAPPING')
        if any(ord(char) < 32 for char in self.blogger):
            raise ValueError('INVALID_INVITATION_MAPPING')
        original = type(self).objects.filter(pk=self.code).first()
        if original and original.blogger != self.blogger:
            raise ValueError('IMMUTABLE_INVITATION_MAPPING')
        if not self._state.adding and self.code != self._loaded_code:
            raise ValueError('IMMUTABLE_INVITATION_MAPPING')
        if self._state.adding:
            if args or kwargs.get('force_update') or kwargs.get('update_fields') is not None:
                raise ValueError('IMMUTABLE_INVITATION_MAPPING')
            # An existence read can become stale before save. Never let Django
            # fall back to UPDATE for a new instance with a supplied code PK.
            kwargs['force_insert'] = True
        result = super().save(*args, **kwargs)
        self._loaded_code = self.code
        return result

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        instance._loaded_code = instance.pk
        return instance

    def delete(self, *args, **kwargs):
        raise ValueError('IMMUTABLE_INVITATION_MAPPING')


class RegistrationAttributionQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValueError('IMMUTABLE_REGISTRATION_ATTRIBUTION')

    def delete(self):
        raise ValueError('IMMUTABLE_REGISTRATION_ATTRIBUTION')

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValueError('IMMUTABLE_REGISTRATION_ATTRIBUTION')

    def bulk_create(self, *args, **kwargs):
        raise ValueError('IMMUTABLE_REGISTRATION_ATTRIBUTION')


class RegistrationAttribution(models.Model):
    objects = RegistrationAttributionQuerySet.as_manager()
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    invitation_code = models.ForeignKey(InvitationCode, on_delete=models.PROTECT)
    registered_at = models.DateTimeField()

    class Meta:
        default_permissions = ()
        verbose_name = '邀请码归因记录'
        verbose_name_plural = '邀请码归因记录'
        permissions = [('view_registration_attribution', '查看邀请码归因记录'),
                       ('export_registration_attribution', '导出邀请码归因记录')]

    def save(self, *args, **kwargs):
        if not self._state.adding or (self.pk and type(self).objects.filter(pk=self.pk).exists()):
            raise ValueError('IMMUTABLE_REGISTRATION_ATTRIBUTION')
        if args or kwargs.get('force_update') or kwargs.get('update_fields') is not None:
            raise ValueError('IMMUTABLE_REGISTRATION_ATTRIBUTION')
        kwargs['force_insert'] = True
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError('IMMUTABLE_REGISTRATION_ATTRIBUTION')


class PurchaseInquiry(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(BillingAccount, on_delete=models.PROTECT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    company = models.CharField(max_length=160)
    seats = models.PositiveIntegerField()
    requirements = models.TextField()
    contact_email = models.EmailField()
    status = models.CharField(max_length=20, default='received')
    request_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)


class AuditEvent(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    account = models.ForeignKey(BillingAccount, null=True, on_delete=models.PROTECT)
    action = models.CharField(max_length=60)
    request_id = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)


class TrialAttempt(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    scenario = models.CharField(max_length=32)
    input_value = models.CharField(max_length=2048)
    input_key = models.CharField(max_length=64)
    request_key = models.CharField(max_length=128)
    task_state = models.CharField(max_length=32, default='running')
    report = models.JSONField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'request_key'], name='trial_request_unique'),
            models.UniqueConstraint(fields=['user'], condition=~models.Q(task_state='irrecoverable_failure'),
                                    name='trial_one_unreleased_attempt'),
            models.CheckConstraint(condition=models.Q(task_state__in=[
                'running', 'cancelled', 'recoverable_failure', 'completed', 'irrecoverable_failure']),
                name='trial_state_valid'),
        ]


class TrialEvent(models.Model):
    attempt = models.ForeignKey(TrialAttempt, on_delete=models.PROTECT, related_name='events')
    event_key = models.CharField(max_length=128)
    kind = models.CharField(max_length=32)
    request_hash = models.CharField(max_length=64)
    evidence_hash = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['attempt', 'event_key'], name='trial_event_unique')]


class AccountProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    avatar_name = models.CharField(max_length=255, blank=True)
    pending_avatar_deletions = models.JSONField(default=list)
    product_updates = models.BooleanField(default=True)
    preference_changed_at = models.DateTimeField(null=True)
    agreement_version = models.CharField(max_length=128, blank=True)
    agreement_accepted_at = models.DateTimeField(null=True)


class AccountSession(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    session_key = models.CharField(max_length=40, unique=True)
    client = models.CharField(max_length=100)
    ip = models.GenericIPAddressField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True)
    sensitive_verified_at = models.DateTimeField(null=True)
    sensitive_method = models.CharField(max_length=16, blank=True)
    sensitive_account_id = models.UUIDField(null=True)
    google_verified_at = models.DateTimeField(null=True)


class AccountPasskey(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    credential_id = models.TextField(unique=True)
    public_key = models.TextField()
    sign_count = models.PositiveBigIntegerField(default=0)
    label = models.CharField(max_length=80)
    synced = models.BooleanField(default=False)
    backed_up = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True)


class PasskeyChallenge(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    purpose = models.CharField(max_length=16)
    challenge = models.TextField()
    session_digest = models.CharField(max_length=64)
    label = models.CharField(max_length=80, blank=True)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True)


class PasskeyRecovery(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    authorized_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True)
    session_digest = models.CharField(max_length=64, default='')


class PasskeyRecoveryCode(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    digest = models.CharField(max_length=64)
    consumed_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user', 'digest'], name='passkey_recovery_code_unique')]


class MemberRemovalQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValueError('IMMUTABLE_MEMBER_REMOVAL')

    def delete(self):
        raise ValueError('IMMUTABLE_MEMBER_REMOVAL')

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValueError('IMMUTABLE_MEMBER_REMOVAL')


class MemberRemoval(models.Model):
    objects = MemberRemovalQuerySet.as_manager()
    account = models.ForeignKey(BillingAccount, on_delete=models.PROTECT)
    membership = models.ForeignKey(Membership, on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    request_key = models.CharField(max_length=64)
    handoff_pending = models.BooleanField(default=False)
    pending_reservation_ids = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['account', 'request_key'], name='member_removal_request_unique')]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            original = type(self).objects.get(pk=self.pk)
            if any(getattr(self, field.attname) != getattr(original, field.attname) for field in self._meta.concrete_fields):
                raise ValueError('IMMUTABLE_MEMBER_REMOVAL')
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError('IMMUTABLE_MEMBER_REMOVAL')


class AccountDeletionChallenge(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    identifier_digest = models.CharField(max_length=64)
    session_digest = models.CharField(max_length=64)
    code_digest = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    delivered = models.BooleanField(default=False)
    attempts = models.PositiveSmallIntegerField(default=0)
    consumed_at = models.DateTimeField(null=True)
    method = models.CharField(max_length=10, default='email')
    password_digest = models.CharField(max_length=64, blank=True)


class TrialIdentityMarker(models.Model):
    method = models.CharField(max_length=10)
    identifier_digest = models.CharField(max_length=64)
    key_fingerprint = models.CharField(max_length=64)
    expires_at = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=['method', 'identifier_digest'], name='trial_identity_marker_unique')]


class AccountDeletionRequest(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    status = models.CharField(max_length=20, default='requested', choices=[('requested', '待处理'), ('reviewing', '核验中'), ('waiting_user', '待用户处理'), ('delayed', '延期'), ('completed', '已注销')])
    policy_version = models.CharField(max_length=80)
    blockers = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    first_response_due_at = models.DateTimeField(null=True)
    completion_due_at = models.DateTimeField(null=True)
    first_responded_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    retain_until = models.DateTimeField()
    delay_reason = models.CharField(max_length=1000, blank=True)
    expected_completion_at = models.DateTimeField(null=True, blank=True)
    progress_message = models.CharField(max_length=1000, blank=True)

    class Meta:
        permissions = [('manage_account_deletion', '核验和处理账号注销申请')]


class AccountDeletionAudit(models.Model):
    request = models.ForeignKey(AccountDeletionRequest, on_delete=models.CASCADE)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT)
    action = models.CharField(max_length=40)
    created_at = models.DateTimeField(auto_now_add=True)


class Consultation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company = models.CharField(max_length=160)
    phone = models.CharField(max_length=32)
    email = models.EmailField(blank=True)
    question = models.TextField()
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    status = models.CharField(max_length=20, choices=[('pending', '待处理'),
        ('in_progress', '跟进中'), ('completed', '已完成')], default='pending')
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    purge_at = models.DateTimeField(null=True, blank=True, db_index=True)
    purged_at = models.DateTimeField(null=True, blank=True)
    version = models.PositiveIntegerField(default=0)
    request_key = models.CharField(max_length=64, unique=True)
    request_hash = models.CharField(max_length=64)

    class Meta:
        permissions = [('manage_consultation', 'Manage sales consultations'),
                       ('purge_consultation', 'Purge consultation personal information')]
        constraints = [
            models.CheckConstraint(condition=models.Q(status__in=['pending', 'in_progress', 'completed']),
                                   name='consultation_status_valid'),
            models.CheckConstraint(condition=(
                models.Q(status='completed', completed_at__isnull=False, purge_at__isnull=False) |
                (models.Q(status__in=['pending', 'in_progress']) &
                 models.Q(completed_at__isnull=True, purge_at__isnull=True))),
                name='consultation_completion_deadline'),
        ]


class ConsultationAudit(models.Model):
    consultation = models.ForeignKey(Consultation, on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=40)
    request_id = models.UUIDField(default=uuid.uuid4)
    created_at = models.DateTimeField(auto_now_add=True)


class InvoiceRequest(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(BillingAccount, on_delete=models.PROTECT)
    order = models.ForeignKey('commerce.Order', on_delete=models.PROTECT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    recipient_email = models.EmailField(max_length=254)
    title = models.CharField(max_length=200)
    tax_number = models.CharField(max_length=32, blank=True)
    status = models.CharField(max_length=20, default='requested', choices=[
        ('requested','待受理'), ('accepted','已受理'), ('needs_information','待补充'),
        ('issued','已开具'), ('sending','发送中'), ('sent','渠道已接受'),
        ('failed','发送失败'), ('unknown','发送结果待核实')])
    request_key = models.CharField(max_length=64)
    request_hash = models.CharField(max_length=64)
    invoice_reference = models.CharField(max_length=128, blank=True)
    provider_reference = models.CharField(max_length=128, blank=True)
    handled_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        permissions = [('manage_invoice', '受理和处理发票申请')]
        constraints = [models.UniqueConstraint(fields=['account','request_key'], name='invoice_request_unique'),
                       models.UniqueConstraint(fields=['order'], name='invoice_order_unique')]


class InvoiceAudit(models.Model):
    request = models.ForeignKey(InvoiceRequest, on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=24)
    created_at = models.DateTimeField(auto_now_add=True)


class NotificationRead(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    notification = models.ForeignKey('commerce.BillingNotification', on_delete=models.PROTECT)
    read_at = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user','notification'], name='notification_read_unique')]


class NotificationDelivery(models.Model):
    notification = models.ForeignKey('commerce.BillingNotification', on_delete=models.PROTECT)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    channel = models.CharField(max_length=8, choices=[('email','email'),('sms','sms')])
    state = models.CharField(max_length=12, default='pending', choices=[
        (value,value) for value in ('pending','sending','sent','delivered','failed','unknown')])
    provider_reference = models.CharField(max_length=128, blank=True)
    attempted_at = models.DateTimeField(null=True)
    confirmed_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['notification','user','channel'], name='notification_delivery_unique')]

class StoreWorkflow(models.Model):
    slug = models.CharField(max_length=40, primary_key=True)
    status = models.CharField(max_length=10, choices=[('preparing', 'preparing'), ('listed', 'listed')],
                              default='preparing')
    name_zh = models.CharField(max_length=60)
    name_en = models.CharField(max_length=120)
    status_changed_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=models.Q(status__in=('preparing', 'listed')),
                                              name='store_workflow_status_valid')]


class StoreDemandSignup(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workflow = models.ForeignKey(StoreWorkflow, on_delete=models.PROTECT, related_name='signups')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    account = models.ForeignKey(BillingAccount, null=True, on_delete=models.PROTECT)
    notify = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['workflow', 'user'], name='store_signup_unique')]


class StoreWorkflowAudit(models.Model):
    workflow = models.ForeignKey(StoreWorkflow, on_delete=models.PROTECT)
    from_status = models.CharField(max_length=10)
    to_status = models.CharField(max_length=10)
    operator = models.CharField(max_length=120)
    reason = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)


class StoreLaunchNotice(models.Model):
    """One launch-notice attempt ledger per signup; identifiers stay out of this table."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    signup = models.ForeignKey(StoreDemandSignup, on_delete=models.PROTECT, related_name='launch_notice')
    channel = models.CharField(max_length=8, choices=[('email', 'email'), ('sms', 'sms')])
    state = models.CharField(max_length=10, default='sending',
                             choices=[(value, value) for value in ('sending', 'sent', 'failed')])
    failure_reason = models.CharField(max_length=60, blank=True)
    attempts = models.PositiveIntegerField(default=0)
    provider_reference = models.CharField(max_length=128, blank=True)
    sent_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['signup'], name='store_launch_notice_unique')]


class StoreApiKey(models.Model):
    """One key per external AI tool; only the SHA-256 of the full key is stored."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(BillingAccount, on_delete=models.PROTECT, related_name='store_api_keys')
    name = models.CharField(max_length=60)
    display_prefix = models.CharField(max_length=24)
    last4 = models.CharField(max_length=4)
    key_hash = models.CharField(max_length=64, unique=True)
    workflows = models.JSONField(default=list)
    monthly_budget = models.PositiveIntegerField()
    per_run_cap = models.PositiveIntegerField()
    validity_days = models.PositiveSmallIntegerField()
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True)
    # Set on the old key when it is rotated or replaced; it keeps working until then.
    rotation_ends_at = models.DateTimeField(null=True)
    replaced_by = models.ForeignKey('self', null=True, on_delete=models.PROTECT, related_name='+')
    source = models.CharField(max_length=8, choices=[('manual', 'manual'), ('device', 'device')])
    client_name = models.CharField(max_length=60, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    last_used_at = models.DateTimeField(null=True)
    rate_window_at = models.DateTimeField(null=True)
    rate_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)


class StoreAccountBudget(models.Model):
    account = models.OneToOneField(BillingAccount, primary_key=True, on_delete=models.PROTECT,
                                   related_name='store_budget')
    monthly_budget = models.PositiveIntegerField(null=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)


class StoreDeviceAuth(models.Model):
    """Device-code grant. Approval fixes the key's visible prefix and last 4 characters; the
    rest is generated when the tool collects it, so the full key is never stored."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    device_code_hash = models.CharField(max_length=64, unique=True)
    user_code = models.CharField(max_length=8, unique=True)
    client_name = models.CharField(max_length=60)
    state = models.CharField(max_length=10, default='pending', choices=[
        (value, value) for value in ('pending', 'approved', 'denied', 'consumed', 'unclaimed')])
    expires_at = models.DateTimeField()
    interval = models.PositiveSmallIntegerField(default=5)
    last_polled_at = models.DateTimeField(null=True)
    account = models.ForeignKey(BillingAccount, null=True, on_delete=models.PROTECT, related_name='+')
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT,
                                    related_name='+')
    api_key = models.ForeignKey(StoreApiKey, null=True, on_delete=models.PROTECT, related_name='+')
    replaced_key = models.ForeignKey(StoreApiKey, null=True, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)


class StoreKeyCall(models.Model):
    key = models.ForeignKey(StoreApiKey, on_delete=models.PROTECT, related_name='calls')
    tool = models.CharField(max_length=40)
    run_id = models.CharField(max_length=40, blank=True)
    ip = models.CharField(max_length=45, blank=True)
    outcome = models.CharField(max_length=40)
    credits = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=['key', '-created_at'], name='store_key_call_recent')]

class StoreBetaAccess(models.Model):
    """Accounts that may quote and run a workflow before it is listed; everyone in the account."""
    workflow = models.ForeignKey(StoreWorkflow, on_delete=models.PROTECT, related_name='beta_accounts')
    account = models.ForeignKey(BillingAccount, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['workflow', 'account'], name='store_beta_unique')]


class StoreBetaAudit(models.Model):
    workflow = models.ForeignKey(StoreWorkflow, on_delete=models.PROTECT)
    account = models.ForeignKey(BillingAccount, on_delete=models.PROTECT, related_name='+')
    action = models.CharField(max_length=6, choices=[('add', 'add'), ('remove', 'remove')])
    operator = models.CharField(max_length=120)
    reason = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)


class StoreQuote(models.Model):
    """A price fixed before a run; credits are only held when a run starts from it."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=8, unique=True)
    account = models.ForeignKey(BillingAccount, on_delete=models.PROTECT, related_name='+')
    workflow = models.ForeignKey(StoreWorkflow, on_delete=models.PROTECT, related_name='+')
    key = models.ForeignKey(StoreApiKey, null=True, on_delete=models.PROTECT, related_name='quotes')
    source = models.CharField(max_length=6, choices=[('web', 'web'), ('app', 'app'), ('agent', 'agent')])
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name='+')
    category = models.CharField(max_length=20)
    file_ids = models.JSONField(default=list)
    units = models.PositiveSmallIntegerField()
    unit_price = models.PositiveIntegerField()
    price_placeholder = models.BooleanField(default=True)
    trial_units = models.PositiveSmallIntegerField(default=0)
    beta = models.BooleanField(default=False)
    list_max = models.PositiveIntegerField()
    max_credits = models.PositiveIntegerField()
    needs_confirm = models.BooleanField(default=False)
    decision = models.CharField(max_length=10, blank=True,
                                choices=[('', ''), ('confirmed', 'confirmed'), ('rejected', 'rejected')])
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name='+')
    decided_at = models.DateTimeField(null=True)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)


class StoreRun(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    number = models.CharField(max_length=20, unique=True)
    account = models.ForeignKey(BillingAccount, on_delete=models.PROTECT, related_name='+')
    workflow = models.ForeignKey(StoreWorkflow, on_delete=models.PROTECT, related_name='+')
    quote = models.OneToOneField(StoreQuote, on_delete=models.PROTECT, related_name='run')
    key = models.ForeignKey(StoreApiKey, null=True, on_delete=models.PROTECT, related_name='runs')
    source = models.CharField(max_length=6, choices=[('web', 'web'), ('app', 'app'), ('agent', 'agent')])
    started_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name='+')
    confirmed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name='+')
    membership = models.ForeignKey(Membership, null=True, on_delete=models.PROTECT, related_name='+')
    idempotency_key = models.CharField(max_length=128, blank=True)
    state = models.CharField(max_length=10, default='queued', choices=[
        (value, value) for value in ('queued', 'running', 'delivered', 'failed', 'cancelled')])
    cancel_requested = models.BooleanField(default=False)
    category = models.CharField(max_length=20)
    beta = models.BooleanField(default=False)
    trial_units = models.PositiveSmallIntegerField(default=0)
    unit_price = models.PositiveIntegerField()
    units = models.PositiveSmallIntegerField()
    reservation_id = models.CharField(max_length=40, blank=True)
    reserved = models.PositiveIntegerField(default=0)
    charged = models.PositiveIntegerField(default=0)
    list_charge = models.PositiveIntegerField(default=0)
    refunded = models.PositiveIntegerField(default=0)
    billable_units = models.PositiveSmallIntegerField(default=0)
    free_units = models.PositiveSmallIntegerField(default=0)
    failure_code = models.CharField(max_length=40, blank=True)
    settle_error = models.CharField(max_length=40, blank=True)
    job_id = models.CharField(max_length=128, blank=True)
    submit_attempts = models.PositiveSmallIntegerField(default=0)
    submitted_at = models.DateTimeField(null=True)
    engine = models.JSONField(default=dict)
    next_sync_at = models.DateTimeField(null=True)
    last_synced_at = models.DateTimeField(null=True)
    retain_until = models.DateTimeField()
    purged_at = models.DateTimeField(null=True)
    finished_at = models.DateTimeField(null=True)
    appeal_deadline = models.DateTimeField(null=True)
    accepted_at = models.DateTimeField(null=True)
    accepted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=['account', '-created_at'], name='store_run_recent'),
                   models.Index(fields=['state', 'next_sync_at'], name='store_run_sync')]
        constraints = [models.UniqueConstraint(fields=['key', 'idempotency_key'],
                                               condition=~models.Q(idempotency_key=''), name='store_run_idempotency')]


class StoreFile(models.Model):
    """An uploaded input or appeal image; the bytes are deleted at expires_at, the row stays."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    account = models.ForeignKey(BillingAccount, on_delete=models.PROTECT, related_name='+')
    purpose = models.CharField(max_length=8, choices=[('input', 'input'), ('appeal', 'appeal')])
    filename = models.CharField(max_length=120)
    content_type = models.CharField(max_length=20)
    size = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    storage_name = models.CharField(max_length=80, blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name='+')
    key = models.ForeignKey(StoreApiKey, null=True, on_delete=models.PROTECT, related_name='+')
    run = models.ForeignKey(StoreRun, null=True, on_delete=models.PROTECT, related_name='files')
    expires_at = models.DateTimeField()
    deleted_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=['expires_at'], name='store_file_expiry')]


class StoreRunUnit(models.Model):
    """One result unit (an image for content review) and its report."""
    run = models.ForeignKey(StoreRun, on_delete=models.PROTECT, related_name='unit_rows')
    position = models.PositiveSmallIntegerField()
    file = models.ForeignKey(StoreFile, null=True, on_delete=models.PROTECT, related_name='+')
    filename = models.CharField(max_length=120)
    state = models.CharField(max_length=10, default='queued', choices=[(value, value) for value in (
        'queued', 'reviewing', 'reviewed', 'no_content', 'rejected', 'failed', 'cancelled')])
    reason = models.CharField(max_length=80, blank=True)
    billable = models.BooleanField(default=False)
    free = models.BooleanField(default=False)
    counts = models.JSONField(default=dict)
    coverage = models.JSONField(default=dict)
    items = models.JSONField(default=list)
    observations = models.JSONField(default=list)
    fetched = models.BooleanField(default=False)
    annotation_state = models.CharField(max_length=10, blank=True)
    annotation_name = models.CharField(max_length=80, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['run', 'position'], name='store_run_unit_unique')]


class StoreTrialUse(models.Model):
    """The first free trial; one per account and workflow, kept after the workflow is listed."""
    account = models.ForeignKey(BillingAccount, on_delete=models.PROTECT, related_name='+')
    workflow = models.ForeignKey(StoreWorkflow, on_delete=models.PROTECT, related_name='+')
    run = models.OneToOneField(StoreRun, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['account', 'workflow'], name='store_trial_unique')]


class StoreAppeal(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    number = models.CharField(max_length=16, unique=True)
    run = models.OneToOneField(StoreRun, on_delete=models.PROTECT, related_name='appeal')
    account = models.ForeignKey(BillingAccount, on_delete=models.PROTECT, related_name='+')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name='+')
    key = models.ForeignKey(StoreApiKey, null=True, on_delete=models.PROTECT, related_name='+')
    units = models.JSONField(default=list)
    item = models.CharField(max_length=20)
    reason = models.TextField(blank=True)
    # Images attached when filing; later supplements are StoreAppealMaterial rows.
    file_ids = models.JSONField(default=list)
    state = models.CharField(max_length=8, default='open', choices=[('open', 'open'), ('decided', 'decided')])
    decisions = models.JSONField(default=dict)
    decision_reason = models.TextField(blank=True)
    decided_by = models.CharField(max_length=120, blank=True)
    decided_at = models.DateTimeField(null=True)
    refund_credits = models.PositiveIntegerField(default=0)
    refund_batch = models.CharField(max_length=40, blank=True)
    notice_channel = models.CharField(max_length=8, blank=True)
    notice_state = models.CharField(max_length=10, blank=True)
    notice_failure = models.CharField(max_length=40, blank=True)
    notice_attempts = models.PositiveSmallIntegerField(default=0)
    notice_reference = models.CharField(max_length=128, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class StoreAppealMaterial(models.Model):
    appeal = models.ForeignKey(StoreAppeal, on_delete=models.PROTECT, related_name='materials')
    note = models.TextField(blank=True)
    file_ids = models.JSONField(default=list)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.PROTECT, related_name='+')
    key = models.ForeignKey(StoreApiKey, null=True, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
