"""
Forms for Industry Tool
"""

# Django
from django import forms
from django.core.exceptions import ValidationError

# AA Industry Tool
from industry_tool.models import BuildJob, Blueprint, IndustryStructure


class BuildJobSubmissionForm(forms.ModelForm):
    """Form for submitting a new build job"""

    blueprint = forms.ModelChoiceField(
        queryset=Blueprint.objects.all().order_by("name"),
        widget=forms.Select(attrs={"class": "form-control"}),
        help_text="Select the blueprint to build",
    )

    quantity = forms.IntegerField(
        min_value=1,
        widget=forms.NumberInput(attrs={"class": "form-control", "placeholder": "1"}),
        help_text="Quantity to build",
    )

    structure = forms.ModelChoiceField(
        queryset=IndustryStructure.objects.all().order_by("name"),
        widget=forms.Select(attrs={"class": "form-control"}),
        required=False,
        help_text="Optional: Select a specific structure (uses default if not set)",
    )

    notes = forms.CharField(
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 4,
                "placeholder": "Add any notes or special requirements",
            }
        ),
        required=False,
    )

    fit_data = forms.CharField(
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 10,
                "placeholder": "Paste EFT or Janice format fit data (optional)",
            }
        ),
        required=False,
        help_text="Optional: Paste complete fit data for multi-item builds",
    )

    class Meta:
        model = BuildJob
        fields = ["blueprint", "quantity", "structure", "notes", "fit_data"]

    def clean_quantity(self):
        """Validate quantity"""
        quantity = self.cleaned_data.get("quantity")
        
        if quantity and quantity <= 0:
            raise ValidationError("Quantity must be greater than 0")
        
        return quantity

    def clean(self):
        """Validate form"""
        cleaned_data = super().clean()
        blueprint = cleaned_data.get("blueprint")
        quantity = cleaned_data.get("quantity")

        if blueprint and quantity:
            # Check if blueprint has materials defined
            if not blueprint.materials.exists():
                raise ValidationError(
                    f"Blueprint '{blueprint.name}' has no materials defined. "
                    "Please ensure the blueprint is properly configured."
                )

        return cleaned_data

    def save(self, commit=True, user=None):
        """Save job with user info"""
        instance = super().save(commit=False)
        
        if user:
            instance.created_by = user
        
        # Set item name from blueprint
        blueprint = instance.blueprint
        if blueprint:
            instance.item_name = blueprint.produced_item_name
        
        # Set initial status - go straight to pending approval
        instance.status = "PENDING_APPROVAL"
        
        if commit:
            instance.save()
        
        return instance


class QuickJobSubmissionForm(forms.Form):
    """Quick form for searching and submitting a job"""

    item_name = forms.CharField(
        max_length=255,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Search for item name...",
                "autocomplete": "off",
            }
        ),
        help_text="Search for the item you want to build",
    )

    quantity = forms.IntegerField(
        min_value=1,
        widget=forms.NumberInput(
            attrs={"class": "form-control", "placeholder": "Quantity"}
        ),
    )


class FitImportForm(forms.Form):
    """Form for importing EFT or Janice format fits"""

    FIT_FORMAT_CHOICES = [
        ("EFT", "EFT Format"),
        ("JANICE", "Janice Format"),
        ("PLAIN_LIST", "Plain List (one item per line with quantity)"),
    ]

    fit_data = forms.CharField(
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 15,
                "placeholder": "Paste fit data here",
            }
        ),
        help_text="Paste your fit in EFT or Janice format",
    )

    fit_format = forms.ChoiceField(
        choices=FIT_FORMAT_CHOICES,
        widget=forms.RadioSelect(attrs={"class": "form-check-input"}),
        initial="EFT",
    )

    quantity = forms.IntegerField(
        min_value=1,
        widget=forms.NumberInput(
            attrs={"class": "form-control", "placeholder": "Number of complete fits"}
        ),
        initial=1,
        help_text="How many complete fits to build",
    )

    def clean_fit_data(self):
        """Validate fit data"""
        fit_data = self.cleaned_data.get("fit_data")
        
        if not fit_data or not fit_data.strip():
            raise ValidationError("Fit data cannot be empty")
        
        return fit_data


class JobSearchForm(forms.Form):
    """Form for searching available jobs"""

    search_query = forms.CharField(
        max_length=255,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Search jobs...",
                "autocomplete": "off",
            }
        ),
        required=False,
    )

    status = forms.MultipleChoiceField(
        choices=[
            ("DRAFT", "Draft"),
            ("PENDING_APPROVAL", "Pending Approval"),
            ("APPROVED", "Approved"),
            ("IN_PROGRESS", "In Progress"),
        ],
        widget=forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
        required=False,
    )

    priority = forms.MultipleChoiceField(
        choices=[
            ("NORMAL", "Normal"),
            ("HIGH", "High Priority"),
        ],
        widget=forms.CheckboxSelectMultiple(attrs={"class": "form-check-input"}),
        required=False,
    )
