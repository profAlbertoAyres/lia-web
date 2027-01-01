from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _
from knox.models import AbstractAuthToken

from core.fields import CrefField, PhoneField, format_cref, format_phone
from core.models import AddressModel
from core.querysets import TenantQuerySet
from core.subdomains import (
    validate_subdomain_available,
    validate_subdomain_format,
)


class UserManager(BaseUserManager):
    """Contas identificadas pelo e-mail, sempre em letras minúsculas."""

    @classmethod
    def normalize_email(cls, email):
        return super().normalize_email(email).lower()

    def get_by_natural_key(self, email):
        return super().get_by_natural_key(self.normalize_email(email))

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError(gettext('O e-mail é obrigatório.'))
        user = self.model(email=self.normalize_email(email), **extra_fields)
        # Sem senha informada, o Django grava uma senha inutilizável.
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields['is_staff'] = True
        extra_fields['is_superuser'] = True
        return self.create_user(email, password, **extra_fields)


class User(AbstractUser):
    username = None
    first_name = None
    last_name = None

    name = models.CharField(_('nome'), max_length=150)
    email = models.EmailField(
        _('e-mail'),
        unique=True,
        error_messages={'unique': _('Já existe uma conta com este e-mail.')},
    )
    phone = PhoneField(_('telefone'), max_length=20)
    photo = models.ImageField(_('foto'), upload_to='users/', blank=True)
    # Código fixo da conta Google (google.py). Só em conta já liberada.
    google_id = models.CharField(
        _('conta Google'),
        max_length=255,
        unique=True,
        null=True,
        editable=False,
    )

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['name', 'phone']

    objects = UserManager()

    class Meta:
        verbose_name = _('usuário')
        verbose_name_plural = _('usuários')

    def save(self, *args, **kwargs):
        # O Django limpa a senha digitada ao salvar.
        has_new_password = self._password is not None
        super().save(*args, **kwargs)
        if has_new_password or not self.is_active:
            # Desliga os aparelhos do aplicativo.
            self.auth_token_set.all().delete()

    @property
    def phone_display(self):
        return format_phone(self.phone)

    @property
    def has_access(self):
        """Já tem como entrar: criou a senha ou usa o Google."""
        return self.has_usable_password() or self.google_id is not None

    def get_full_name(self):
        return self.name

    def get_short_name(self):
        return self.name


class AppToken(AbstractAuthToken):
    """Aparelho conectado ao aplicativo. O código fica guardado embaralhado."""

    device = models.CharField(_('aparelho'), max_length=100)

    class Meta:
        verbose_name = _('aparelho conectado')
        verbose_name_plural = _('aparelhos conectados')


class Modality(models.Model):
    """O que o professor ensina, como musculação e corrida."""

    name = models.CharField(_('nome'), max_length=50, unique=True)
    is_active = models.BooleanField(_('ativa'), default=True)

    class Meta:
        verbose_name = _('modalidade')
        verbose_name_plural = _('modalidades')
        ordering = ['name']

    def __str__(self):
        return self.name


class ServiceMode(models.Model):
    """Como o professor atende: online, presencial."""

    name = models.CharField(_('nome'), max_length=50, unique=True)
    is_active = models.BooleanField(_('ativa'), default=True)

    class Meta:
        verbose_name = _('forma de atendimento')
        verbose_name_plural = _('formas de atendimento')
        ordering = ['name']

    def __str__(self):
        return self.name


class ApprovalStatus(models.TextChoices):
    PENDING = 'pending', _('Pendente')
    APPROVED = 'approved', _('Aprovado')
    REJECTED = 'rejected', _('Recusado')


class TeacherProfileQuerySet(models.QuerySet):
    def awaiting_email(self):
        """Cadastrados pelo site que ainda não confirmaram o e-mail."""
        return self.filter(
            status=ApprovalStatus.PENDING, email_confirmed_at=None
        )

    def awaiting_approval(self):
        return self.filter(
            status=ApprovalStatus.PENDING, email_confirmed_at__isnull=False
        )

    def published(self):
        """Professores com página pública aberta."""
        return self.select_related('user').filter(
            status=ApprovalStatus.APPROVED, user__is_active=True
        )

    def open_to_students(self):
        """Sem modalidade ou atendimento, o aluno não teria como se cadastrar."""
        return self.published().filter(
            pk__in=TeacherModality.objects.filter(
                modality__is_active=True
            ).values('teacher')
        ).filter(
            pk__in=self.model.service_modes.through.objects.filter(
                servicemode__is_active=True
            ).values('teacherprofile')
        )


class TeacherProfile(AddressModel):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='teacher_profile',
        verbose_name=_('usuário'),
    )
    cref = CrefField(_('CREF'), max_length=20)
    subdomain = models.CharField(
        _('endereço da página'),
        max_length=63,
        unique=True,
        validators=[validate_subdomain_format, validate_subdomain_available],
        error_messages={
            'unique': _('Este endereço já está em uso. Escolha outro.'),
        },
    )
    headline = models.CharField(_('frase curta'), max_length=120, blank=True)
    bio = models.TextField(_('apresentação'), blank=True)
    since_year = models.PositiveSmallIntegerField(
        _('atende desde (ano)'), null=True, blank=True
    )
    extra_info = models.TextField(_('outras informações'), blank=True)
    show_whatsapp = models.BooleanField(
        _('mostrar o botão do WhatsApp'), default=False
    )
    other_locations = models.TextField(_('outros locais'), blank=True)
    instagram = models.URLField('Instagram', blank=True)
    youtube = models.URLField('YouTube', blank=True)
    tiktok = models.URLField('TikTok', blank=True)
    facebook = models.URLField('Facebook', blank=True)
    modalities = models.ManyToManyField(
        Modality,
        through='TeacherModality',
        blank=True,
        related_name='teachers',
        verbose_name=_('modalidades'),
    )
    service_modes = models.ManyToManyField(
        ServiceMode,
        blank=True,
        related_name='teachers',
        verbose_name=_('atendimento'),
    )
    status = models.CharField(
        _('situação'),
        max_length=10,
        choices=ApprovalStatus,
        default=ApprovalStatus.PENDING,
    )
    rejection_reason = models.TextField(_('motivo da recusa'), blank=True)
    # Vazio também em quem a administração cadastrou: esse já nasce aprovado e
    # prova o e-mail ao criar a senha.
    email_confirmed_at = models.DateTimeField(
        _('e-mail confirmado em'), null=True, blank=True, editable=False
    )

    AWAITING_EMAIL = 'awaiting_email'

    objects = TeacherProfileQuerySet.as_manager()

    class Meta:
        verbose_name = _('professor')
        verbose_name_plural = _('professores')
        constraints = [
            models.CheckConstraint(
                condition=~Q(status=ApprovalStatus.REJECTED)
                | ~Q(rejection_reason=''),
                name='teacher_rejection_needs_reason',
                violation_error_message=_('Informe o motivo da recusa.'),
            ),
        ]

    def __str__(self):
        return self.user.name

    @property
    def cref_display(self):
        return format_cref(self.cref)

    @property
    def is_awaiting_email(self):
        return (
            self.status == ApprovalStatus.PENDING
            and self.email_confirmed_at is None
        )

    @property
    def stage(self):
        """Aba da administração em que o cadastro aparece."""
        return self.AWAITING_EMAIL if self.is_awaiting_email else self.status

    @property
    def is_approved(self):
        return self.status == ApprovalStatus.APPROVED

    @property
    def is_read_only(self):
        """Em atraso com a plataforma, passada a tolerância."""
        return any(
            charge.is_blocking for charge in self.platform_charges.unpaid()
        )

    @property
    def accepts_students(self):
        """O cadastro do aluno pede uma modalidade e um atendimento."""
        return (
            self.modalities.filter(is_active=True).exists()
            and self.service_modes.filter(is_active=True).exists()
        )


class TeacherModality(models.Model):
    """Modalidade atendida, com a descrição feita pelo professor."""

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name='teacher_modalities',
        verbose_name=_('professor'),
    )
    modality = models.ForeignKey(
        Modality,
        on_delete=models.PROTECT,
        related_name='teacher_modalities',
        verbose_name=_('modalidade'),
    )
    description = models.TextField(_('descrição'), blank=True)
    differential = models.TextField(_('diferencial'), blank=True)

    class Meta:
        verbose_name = _('modalidade do professor')
        verbose_name_plural = _('modalidades do professor')
        ordering = ['modality__name']
        constraints = [
            models.UniqueConstraint(
                fields=['teacher', 'modality'], name='unique_teacher_modality'
            ),
        ]

    def __str__(self):
        return f'{self.teacher} / {self.modality}'


class Education(models.Model):
    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name='educations',
        verbose_name=_('professor'),
    )
    course = models.CharField(_('curso'), max_length=150)
    institution = models.CharField(_('instituição'), max_length=150)
    year = models.PositiveSmallIntegerField(_('ano'))

    class Meta:
        verbose_name = _('formação')
        verbose_name_plural = _('formações')
        ordering = ['-year', 'pk']

    def __str__(self):
        return self.course


class WorkStep(models.Model):
    """Passo de “Como trabalho”, na ordem em que foi escrito."""

    MAX_STEPS = 4

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.CASCADE,
        related_name='work_steps',
        verbose_name=_('professor'),
    )
    title = models.CharField(_('título'), max_length=60)
    text = models.TextField(_('texto'), max_length=300)

    class Meta:
        verbose_name = _('passo do trabalho')
        verbose_name_plural = _('passos do trabalho')
        ordering = ['pk']

    def __str__(self):
        return self.title


class StudentProfile(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='student_profile',
        verbose_name=_('usuário'),
    )
    birth_date = models.DateField(_('data de nascimento'))

    class Meta:
        verbose_name = _('aluno')
        verbose_name_plural = _('alunos')

    def __str__(self):
        return self.user.name

    @property
    def has_teacher(self):
        """Tem professor, ou espera a resposta de um."""
        return self.teacher_links.filter(
            status__in=[LinkStatus.PENDING, LinkStatus.APPROVED]
        ).exists()

    @property
    def age(self):
        today, birth = timezone.localdate(), self.birth_date
        had_birthday = (today.month, today.day) >= (birth.month, birth.day)
        return today.year - birth.year - (not had_birthday)


class LinkStatus(models.TextChoices):
    PENDING = 'pending', _('Pendente')
    APPROVED = 'approved', _('Aprovado')
    REJECTED = 'rejected', _('Recusado')
    ENDED = 'ended', _('Encerrado')


class TeacherStudentQuerySet(TenantQuerySet):
    teacher_lookup = 'teacher'
    student_lookup = 'student'

    def active_for(self, teacher):
        """Alunos com que o professor pode trabalhar."""
        return (
            self.for_teacher(teacher)
            .filter(status=LinkStatus.APPROVED)
            .select_related(
                'student__user', 'teacher__user', 'modality', 'service_mode'
            )
        )

    def pending_requests(self):
        """Pedidos de alunos que esperam a resposta do professor."""
        return self.filter(
            status=LinkStatus.PENDING,
            requested_by=TeacherStudent.RequestedBy.STUDENT,
        )

    def open_invites(self):
        """Convites de professores que esperam a resposta do aluno."""
        return self.filter(
            status=LinkStatus.PENDING,
            requested_by=TeacherStudent.RequestedBy.TEACHER,
        )

    def unaccepted_invites(self):
        return self.filter(
            status__in=[LinkStatus.PENDING, LinkStatus.REJECTED],
            requested_by=TeacherStudent.RequestedBy.TEACHER,
        )

    def rejected_requests(self):
        return self.filter(
            status=LinkStatus.REJECTED,
            requested_by=TeacherStudent.RequestedBy.STUDENT,
        )


class TeacherStudent(models.Model):
    """Vínculo entre um professor e um aluno."""

    class RequestedBy(models.TextChoices):
        TEACHER = 'teacher', _('Professor')
        STUDENT = 'student', _('Aluno')

    teacher = models.ForeignKey(
        TeacherProfile,
        on_delete=models.PROTECT,
        related_name='student_links',
        verbose_name=_('professor'),
    )
    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.PROTECT,
        related_name='teacher_links',
        verbose_name=_('aluno'),
    )
    modality = models.ForeignKey(
        Modality,
        on_delete=models.PROTECT,
        related_name='teacher_student_links',
        verbose_name=_('modalidade'),
    )
    service_mode = models.ForeignKey(
        ServiceMode,
        on_delete=models.PROTECT,
        related_name='teacher_student_links',
        verbose_name=_('atendimento'),
    )
    status = models.CharField(
        _('situação'),
        max_length=10,
        choices=LinkStatus,
        default=LinkStatus.PENDING,
    )
    requested_by = models.CharField(
        _('solicitado por'),
        max_length=10,
        choices=RequestedBy,
    )
    # Escolhido pelo aluno no pedido; o combinado fica em billing.BillingPlan.
    interest_plan = models.ForeignKey(
        'showcase.Plan',
        on_delete=models.SET_NULL,
        related_name='interested_links',
        verbose_name=_('plano de interesse'),
        null=True,
        blank=True,
    )
    rejection_reason = models.TextField(_('motivo da recusa'), blank=True)
    # O convite recusado pelo aluno pode ser repetido uma vez.
    invites_sent = models.PositiveSmallIntegerField(_('convites'), default=0)

    MAX_INVITES = 2

    objects = TeacherStudentQuerySet.as_manager()

    class Meta:
        verbose_name = _('vínculo entre professor e aluno')
        verbose_name_plural = _('vínculos entre professores e alunos')
        constraints = [
            models.UniqueConstraint(
                fields=['teacher', 'student'],
                name='unique_teacher_student',
                violation_error_message=_(
                    'Este aluno já tem um vínculo com este professor.'
                ),
            ),
            # O motivo é obrigatório quando o professor recusa o pedido do aluno.
            models.CheckConstraint(
                condition=~Q(status=LinkStatus.REJECTED)
                | Q(requested_by='teacher')
                | ~Q(rejection_reason=''),
                name='student_rejection_needs_reason',
                violation_error_message=_('Informe o motivo da recusa.'),
            ),
        ]

    def __str__(self):
        return f'{self.teacher} / {self.student}'

    def as_option(self):
        """Opção da janela de pesquisa (core/pickers.py)."""
        return {
            'pk': self.pk,
            'name': str(self.student),
            'detail': f'{self.modality}, {self.service_mode}',
        }

    @property
    def service_display(self):
        return f'{self.modality} · {self.service_mode}'

    @property
    def can_be_invited_again(self):
        if self.status == LinkStatus.ENDED:
            return True
        return (
            self.status == LinkStatus.REJECTED
            and self.requested_by == self.RequestedBy.TEACHER
            and self.invites_sent < self.MAX_INVITES
        )

    @property
    def can_be_requested_again(self):
        """Pedido recusado pelo professor só ele reabre, aprovando."""
        return self.status == LinkStatus.ENDED or (
            self.status == LinkStatus.REJECTED
            and self.requested_by == self.RequestedBy.TEACHER
        )

    @property
    def can_be_approved(self):
        """Pedido do aluno pendente, ou recusado antes pelo professor."""
        return self.requested_by == self.RequestedBy.STUDENT and (
            self.status in (LinkStatus.PENDING, LinkStatus.REJECTED)
        )
