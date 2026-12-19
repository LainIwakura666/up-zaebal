"""Формы Django для сценариев аренды, возврата, ТО и симулятора телеметрии."""

from django import forms
from django.utils import timezone

from .models import AddonOption, MaintenanceTicket, Scooter, Tariff


class RentalOrderForm(forms.Form):
    """Форма оформления бронирования самоката с расчётом и согласием 152-ФЗ."""

    tariff = forms.ModelChoiceField(
        queryset=Tariff.objects.all(),
        label='Тариф аренды',
        empty_label=None,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    units = forms.IntegerField(
        min_value=1,
        max_value=30,
        initial=1,
        label='Количество периодов',
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': 1, 'max': 30}),
    )
    start_date = forms.DateField(
        initial=timezone.localdate,
        label='Дата начала аренды',
        widget=forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-control'}),
    )
    addons = forms.ModelMultipleChoiceField(
        queryset=AddonOption.objects.all(),
        required=False,
        label='Дополнительные опции',
        widget=forms.CheckboxSelectMultiple(attrs={'class': 'form-check-input'}),
    )
    pdn_consent_accepted = forms.BooleanField(
        required=False,
        label='Даю согласие на обработку персональных данных в соответствии с ФЗ № 152-ФЗ',
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )
    payment_confirmed = forms.BooleanField(
        required=False,
        initial=True,
        label='Подтверждаю оплату заказа (демо-заглушка платёжного шлюза)',
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )

    def clean_pdn_consent_accepted(self) -> bool:
        accepted = self.cleaned_data.get('pdn_consent_accepted')
        if not accepted:
            raise forms.ValidationError(
                'Необходимо подтвердить согласие на обработку персональных данных (152-ФЗ).'
            )
        return True

    def clean_payment_confirmed(self) -> bool:
        confirmed = self.cleaned_data.get('payment_confirmed')
        if not confirmed:
            raise forms.ValidationError(
                'Для подтверждения бронирования отметьте подтверждение оплаты (заглушка).'
            )
        return True


class ReturnScooterForm(forms.Form):
    """Форма приёмки возврата самоката диспетчером."""

    actual_end_date = forms.DateField(
        required=False,
        label='Фактическая дата возврата',
        widget=forms.DateInput(
            format='%Y-%m-%d',
            attrs={'type': 'date', 'class': 'form-control form-control-sm'},
        ),
    )
    send_to_maintenance = forms.BooleanField(
        required=False,
        label='Отправить на ТО',
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
    )
    trip_km = forms.IntegerField(
        required=False,
        min_value=0,
        initial=0,
        label='Пробег за аренду (км)',
        widget=forms.NumberInput(attrs={'class': 'form-control form-control-sm', 'min': 0}),
    )
    battery_pct = forms.IntegerField(
        required=False,
        min_value=0,
        max_value=100,
        label='Остаток заряда (%)',
        widget=forms.NumberInput(
            attrs={'class': 'form-control form-control-sm', 'min': 0, 'max': 100}
        ),
    )
    issue_notes = forms.CharField(
        required=False,
        max_length=255,
        label='Комментарий приёмки',
        widget=forms.TextInput(
            attrs={'class': 'form-control form-control-sm', 'placeholder': 'Замечания при осмотре'}
        ),
    )


class MaintenanceTicketCreateForm(forms.Form):
    """Форма подачи заявки на поломку или плановое ТО."""

    issue_type = forms.ChoiceField(
        choices=MaintenanceTicket.IssueType.choices,
        label='Тип проблемы',
        widget=forms.Select(attrs={'class': 'form-select form-select-sm'}),
    )
    description = forms.CharField(
        label='Описание неисправности',
        widget=forms.Textarea(
            attrs={
                'class': 'form-control form-control-sm',
                'rows': 2,
                'placeholder': 'Опишите проблему (например, спустило заднее колесо или слабый тормоз)',
            }
        ),
    )


class MaintenanceTicketCompleteForm(forms.Form):
    """Форма закрытия заявки ТО механиком."""

    battery_pct = forms.IntegerField(
        min_value=0,
        max_value=100,
        initial=100,
        label='Заряд АКБ после ТО (%)',
        widget=forms.NumberInput(
            attrs={'class': 'form-control form-control-sm', 'min': 0, 'max': 100}
        ),
    )
    resolution_notes = forms.CharField(
        required=False,
        label='Выполненные работы',
        widget=forms.Textarea(
            attrs={
                'class': 'form-control form-control-sm',
                'rows': 2,
                'placeholder': 'Проведена диагностика, подтянут тормоз, АКБ заряжен до 100%',
            }
        ),
    )


class TelemetrySimForm(forms.Form):
    """Форма эмуляции IoT-телеметрии самоката (заглушка датчиков)."""

    scooter = forms.ModelChoiceField(
        queryset=Scooter.objects.select_related('hub').exclude(status=Scooter.Status.RETIRED),
        label='Электросамокат',
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    battery_pct = forms.IntegerField(
        min_value=0,
        max_value=100,
        initial=15,
        label='Новый уровень заряда АКБ (%)',
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': 0, 'max': 100}),
    )
    add_km = forms.IntegerField(
        min_value=0,
        initial=50,
        label='Добавить пробег (км)',
        widget=forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
    )
