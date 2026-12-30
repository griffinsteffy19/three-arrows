import json

from django import forms

from . import rules
from .models import Company, Position

LEG_LABELS = {
    rules.SHORT_PUT: "Put sold (strike)",
    rules.LONG_PUT: "Put bought (strike)",
    rules.SHORT_CALL: "Call sold (strike)",
    rules.LONG_CALL: "Call bought (strike)",
}


class CompanyForm(forms.ModelForm):
    class Meta:
        model = Company
        fields = ["symbol", "name", "floor", "ceiling", "sticker_price", "buy_price", "is_active"]

    def clean_symbol(self):
        return self.cleaned_data["symbol"].upper()

    def clean(self):
        data = super().clean()
        if data.get("floor") and data.get("ceiling") and data["floor"] >= data["ceiling"]:
            self.add_error("ceiling", "The ceiling has to be above the floor.")
        return data


def _day_input():
    return forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class PositionForm(forms.ModelForm):
    """Shows only the strikes this kind of trade has. Money is typed as a positive amount per share, and
    stored as negative where it was paid out."""

    money = forms.FloatField(min_value=0)

    class Meta:
        model = Position
        fields = ["symbol", "expiry", *rules.LEGS, "contracts", "stock_cost", "opened_on", "note"]
        widgets = {
            "expiry": _day_input(),
            "opened_on": _day_input(),
            "note": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, kind, **kwargs):
        super().__init__(*args, **kwargs)
        self.kind = kind
        for leg, label in LEG_LABELS.items():
            if leg in kind.legs:
                self.fields[leg].label, self.fields[leg].required = label, True
            else:
                del self.fields[leg]
        if not kind.needs_stock:
            del self.fields["stock_cost"]
        if kind.symbols:
            self.fields["symbol"] = forms.ChoiceField(choices=[(s, s.lstrip("^")) for s in kind.symbols])
        self.fields["money"].label = "Paid per share" if kind.pays else "Received per share"
        if self.instance.pk:
            self.fields["money"].initial = abs(self.instance.credit)
        self.order_fields(["symbol", "expiry", *rules.LEGS, "money"])

    def clean_symbol(self):
        return self.cleaned_data["symbol"].upper()

    def clean(self):
        data = super().clean()
        for short, long, wrong in (
            (rules.SHORT_PUT, rules.LONG_PUT, "The put bought has to be below the put sold."),
            (rules.SHORT_CALL, rules.LONG_CALL, "The call bought has to be above the call sold."),
        ):
            if data.get(short) and data.get(long):
                width = (data[short] - data[long]) * (1 if short == rules.SHORT_PUT else -1)
                if width <= 0:
                    self.add_error(long, wrong)
                elif data.get("money") and data["money"] >= width:
                    self.add_error("money", "This has to be less than the distance between the strikes.")
        if (
            data.get(rules.SHORT_PUT)
            and data.get(rules.SHORT_CALL)
            and data[rules.SHORT_PUT] >= data[rules.SHORT_CALL]
        ):
            self.add_error(rules.SHORT_CALL, "The call sold has to be above the put sold.")
        return data

    def save(self, commit=True):
        position = self.instance
        position.kind = self.kind.key
        position.credit = self.cleaned_data["money"] * (-1 if self.kind.pays else 1)
        if self.changed_data:
            position.alert = ""  # judged on other numbers; the next check decides again
        return super().save(commit)


class CloseForm(forms.Form):
    closed_on = forms.DateField(widget=_day_input())
    money = forms.FloatField(min_value=0, initial=0, help_text="0 if it expired worthless.")

    def __init__(self, *args, kind, **kwargs):
        super().__init__(*args, **kwargs)
        self.kind = kind
        self.fields["money"].label = "Received per share" if kind.pays else "Paid per share to close"

    def apply(self, position):
        position.closed_on = self.cleaned_data["closed_on"]
        position.closing_cost = self.cleaned_data["money"] * (-1 if self.kind.pays else 1)
        position.alert = ""
        position.save()


class RulesForm(forms.Form):
    file = forms.FileField(
        label="Rules file (JSON)", widget=forms.FileInput(attrs={"accept": ".json,application/json"})
    )

    def clean_file(self):
        upload = self.cleaned_data["file"]
        if upload.size > 1_000_000:
            raise forms.ValidationError("The file is too large.")
        try:
            # Python also accepts NaN and Infinity, which aren't JSON and can't be stored.
            return json.loads(upload.read().decode("utf-8-sig"), parse_constant=_refuse)
        except json.JSONDecodeError as exc:
            raise forms.ValidationError(f"Not valid JSON: {exc.msg}, line {exc.lineno}.") from exc
        except (ValueError, RecursionError) as exc:
            raise forms.ValidationError("Not valid JSON.") from exc


def _refuse(constant):
    raise ValueError(constant)
