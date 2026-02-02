"""
App Models
Create your models in here
"""

# Django
from django.db import models
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator
from decimal import Decimal


class General(models.Model):
    """Meta model for app permissions"""

    class Meta:
        """Meta definitions"""

        managed = False
        default_permissions = ()
        permissions = (
            ("basic_access", "Can access this app"),
            ("submit_job", "Can submit build jobs"),
            ("claim_job", "Can claim build jobs"),
            ("approve_job", "Can approve build jobs"),
            ("manage_stock", "Can manage stock levels"),
            ("view_reports", "Can view reports"),
            ("view_bom", "Can view bill of materials"),
        )


class Blueprint(models.Model):
    """Blueprint information"""

    BLUEPRINT_TYPE_CHOICES = [
        ("T1_BPC", "T1 Blueprint Copy"),
        ("T1_BPO", "T1 Blueprint Original"),
        ("T2_BPC", "T2 Blueprint Copy"),
        ("T2_BPO", "T2 Blueprint Original"),
        ("REACTION", "Reaction"),
    ]

    eve_type_id = models.BigIntegerField(unique=True, help_text="EVE Online type ID")
    name = models.CharField(max_length=255)
    blueprint_type = models.CharField(max_length=20, choices=BLUEPRINT_TYPE_CHOICES)
    material_efficiency = models.IntegerField(
        default=0, validators=[MinValueValidator(0)], help_text="ME level"
    )
    time_efficiency = models.IntegerField(
        default=0, validators=[MinValueValidator(0)], help_text="TE level"
    )
    max_runs = models.IntegerField(
        null=True, blank=True, help_text="Max runs for BPC, null for BPO"
    )
    produced_item_type_id = models.BigIntegerField(help_text="EVE type ID of produced item")
    produced_item_name = models.CharField(max_length=255)
    produced_quantity = models.IntegerField(default=1)
    build_time_seconds = models.IntegerField(help_text="Build time in seconds")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Blueprint"
        verbose_name_plural = "Blueprints"

    def __str__(self):
        return f"{self.name} ({self.blueprint_type})"


class Material(models.Model):
    """Material requirements for blueprints"""

    blueprint = models.ForeignKey(
        Blueprint, on_delete=models.CASCADE, related_name="materials"
    )
    eve_type_id = models.BigIntegerField(help_text="EVE Online type ID")
    material_name = models.CharField(max_length=255)
    quantity = models.IntegerField(validators=[MinValueValidator(1)])
    is_reaction = models.BooleanField(default=False)

    class Meta:
        unique_together = ("blueprint", "eve_type_id")
        verbose_name = "Material"
        verbose_name_plural = "Materials"

    def __str__(self):
        return f"{self.material_name} (x{self.quantity}) for {self.blueprint.name}"


class BuildJob(models.Model):
    """Build job submission"""

    STATUS_CHOICES = [
        ("DRAFT", "Draft"),
        ("PENDING_APPROVAL", "Pending Approval"),
        ("APPROVED", "Approved"),
        ("IN_PROGRESS", "In Progress"),
        ("COMPLETED", "Completed"),
        ("CANCELLED", "Cancelled"),
    ]

    PRIORITY_CHOICES = [
        ("NORMAL", "Normal"),
        ("HIGH", "High Priority"),
    ]

    # Basic Info
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="build_jobs_created")
    blueprint = models.ForeignKey(Blueprint, on_delete=models.PROTECT, related_name="build_jobs")
    item_name = models.CharField(max_length=255)
    quantity = models.IntegerField(validators=[MinValueValidator(1)])
    
    # Status and Workflow
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="DRAFT")
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default="NORMAL")
    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="build_jobs_approved",
    )
    
    # Costs and Pricing
    build_cost = models.DecimalField(
        max_digits=15, decimal_places=2, null=True, blank=True, help_text="Total material cost"
    )
    sell_price = models.DecimalField(
        max_digits=15, decimal_places=2, null=True, blank=True, help_text="Quoted sell price"
    )
    profit = models.DecimalField(
        max_digits=15, decimal_places=2, null=True, blank=True, default=0
    )
    
    # Job Metadata
    notes = models.TextField(blank=True)
    fit_data = models.TextField(blank=True, help_text="EFT or Janice format fit")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    estimated_completion = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Build Job"
        verbose_name_plural = "Build Jobs"

    def __str__(self):
        return f"{self.item_name} x{self.quantity} - {self.status}"

    @property
    def total_claimed_quantity(self):
        """Get total quantity claimed for this job (including ACTIVE and IN_PROGRESS)"""
        return self.claims.filter(status__in=["ACTIVE", "IN_PROGRESS"]).aggregate(
            total=models.Sum("quantity")
        )["total"] or 0

    @property
    def remaining_quantity(self):
        """Get remaining quantity to be built"""
        return self.quantity - self.total_claimed_quantity


class BuildClaim(models.Model):
    """Claim to build a quantity of items from a job"""

    STATUS_CHOICES = [
        ("ACTIVE", "Active"),
        ("IN_PROGRESS", "In Progress"),
        ("COMPLETED", "Completed"),
        ("CANCELLED", "Cancelled"),
    ]

    build_job = models.ForeignKey(BuildJob, on_delete=models.CASCADE, related_name="claims")
    claimed_by = models.ForeignKey(User, on_delete=models.PROTECT)
    quantity = models.IntegerField(validators=[MinValueValidator(1)])
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="ACTIVE")
    
    # Line/slot management
    lines_required = models.IntegerField(default=1, help_text="Number of industry lines needed")
    
    # Timestamps
    claimed_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["claimed_at"]
        verbose_name = "Build Claim"
        verbose_name_plural = "Build Claims"

    def __str__(self):
        return f"{self.claimed_by.username} - {self.build_job.item_name} x{self.quantity}"


class StockItem(models.Model):
    """Inventory stock tracking"""

    eve_type_id = models.BigIntegerField(unique=True)
    item_name = models.CharField(max_length=255)
    quantity = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    buffer_quantity = models.IntegerField(default=0, help_text="Treated as unavailable")
    last_updated = models.DateTimeField(auto_now=True)
    
    # Configuration
    is_exception = models.BooleanField(
        default=False, help_text="Always treat as 0 available"
    )

    class Meta:
        ordering = ["item_name"]
        verbose_name = "Stock Item"
        verbose_name_plural = "Stock Items"

    def __str__(self):
        return f"{self.item_name} x{self.quantity}"

    @property
    def available_quantity(self):
        """Get available quantity after buffer and exceptions"""
        if self.is_exception:
            return 0
        return max(0, self.quantity - self.buffer_quantity)


class IndustryStructure(models.Model):
    """Eve Online structure used for manufacturing/reactions"""

    STRUCTURE_TYPE_CHOICES = [
        ("RAITARU", "Raitaru (Medium)"),
        ("AZBEL", "Azbel (Large)"),
        ("SOTIYO", "Sotiyo (X-Large)"),
        ("TATARA", "Tatara (Refinery)"),
        ("ATHANOR", "Athanor (Refinery)"),
        ("NPC", "NPC Station"),
    ]

    name = models.CharField(max_length=255)
    eve_structure_id = models.BigIntegerField(null=True, blank=True)
    structure_type = models.CharField(max_length=20, choices=STRUCTURE_TYPE_CHOICES)
    system = models.CharField(max_length=100)
    
    # Efficiency Settings
    manufacturing_tax = models.DecimalField(
        max_digits=5, decimal_places=2, default=2.0, help_text="Tax percentage"
    )
    reaction_tax = models.DecimalField(
        max_digits=5, decimal_places=2, default=2.0, help_text="Tax percentage"
    )
    rig_efficiency_bonus = models.IntegerField(default=0, help_text="% bonus from rigs")
    
    is_default = models.BooleanField(default=False)

    class Meta:
        verbose_name = "Industry Structure"
        verbose_name_plural = "Industry Structures"

    def __str__(self):
        return f"{self.name} ({self.structure_type}) - {self.system}"


class BuildPayout(models.Model):
    """Payout record for builders"""

    STATUS_CHOICES = [
        ("PENDING", "Pending"),
        ("APPROVED", "Approved"),
        ("PAID", "Paid"),
    ]

    claim = models.OneToOneField(
        BuildClaim, on_delete=models.CASCADE, related_name="payout"
    )
    character = models.ForeignKey(User, on_delete=models.PROTECT)
    payout_amount = models.DecimalField(max_digits=15, decimal_places=2)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="PENDING")
    
    minutes_worked = models.IntegerField(help_text="Total minutes spent on job")
    calculated_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-calculated_at"]
        verbose_name = "Build Payout"
        verbose_name_plural = "Build Payouts"

    def __str__(self):
        return f"{self.character.username} - {self.payout_amount} ISK"


class JobTag(models.Model):
    """Tags for reporting and categorization"""

    TAG_TYPE_CHOICES = [
        ("CORP", "Corp"),
        ("ALLIANCE", "Alliance"),
        ("PERSONAL", "Personal"),
        ("CUSTOM", "Custom"),
    ]

    build_job = models.ForeignKey(BuildJob, on_delete=models.CASCADE, related_name="tags")
    tag_type = models.CharField(max_length=20, choices=TAG_TYPE_CHOICES)
    tag_value = models.CharField(max_length=100)

    class Meta:
        verbose_name = "Job Tag"
        verbose_name_plural = "Job Tags"

    def __str__(self):
        return f"{self.tag_type}: {self.tag_value}"


class BuildRequest(models.Model):
    """Build request containing multiple items with material breakdown"""

    STATUS_CHOICES = [
        ("DRAFT", "Draft"),
        ("PENDING_APPROVAL", "Pending Approval"),
        ("APPROVED", "Approved"),
        ("IN_PROGRESS", "In Progress"),
        ("COMPLETED", "Completed"),
        ("CANCELLED", "Cancelled"),
    ]

    PRIORITY_CHOICES = [
        ("NORMAL", "Normal"),
        ("HIGH", "High Priority"),
    ]

    # Request metadata
    name = models.CharField(max_length=255, help_text="Request name/description")
    created_by = models.ForeignKey(User, on_delete=models.PROTECT, related_name="build_requests_created")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="DRAFT")
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default="NORMAL")
    
    # Manufacturing settings
    structure = models.ForeignKey(
        IndustryStructure,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        help_text="Structure to use for manufacturing"
    )
    
    # Pricing
    total_material_cost = models.DecimalField(
        max_digits=20, decimal_places=2, null=True, blank=True
    )
    quoted_price = models.DecimalField(
        max_digits=20, decimal_places=2, null=True, blank=True
    )
    markup_percentage = models.DecimalField(
        max_digits=5, decimal_places=2, default=10.0, help_text="% markup over cost"
    )
    
    # Approval
    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="build_requests_approved",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    # Additional data
    fit_data = models.TextField(blank=True, help_text="EFT/Janice format fit data")
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Build Request"
        verbose_name_plural = "Build Requests"

    def __str__(self):
        return f"{self.name} ({self.status})"

    @property
    def total_items(self):
        """Get total number of unique items in request"""
        return self.items.count()

    @property
    def total_builds(self):
        """Get total number of builds across all items"""
        return self.items.aggregate(total=models.Sum("quantity"))["total"] or 0


class BuildRequestItem(models.Model):
    """Individual item within a build request"""

    build_request = models.ForeignKey(
        BuildRequest, on_delete=models.CASCADE, related_name="items"
    )
    blueprint = models.ForeignKey(Blueprint, on_delete=models.PROTECT)
    item_name = models.CharField(max_length=255)
    quantity = models.IntegerField(validators=[MinValueValidator(1)])
    
    # Material efficiency settings (can override blueprint defaults)
    material_efficiency = models.IntegerField(
        null=True, blank=True, help_text="Override ME level (uses blueprint ME if null)"
    )
    
    # Cost tracking
    unit_material_cost = models.DecimalField(
        max_digits=15, decimal_places=2, null=True, blank=True
    )
    total_material_cost = models.DecimalField(
        max_digits=15, decimal_places=2, null=True, blank=True
    )
    
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["item_name"]
        verbose_name = "Build Request Item"
        verbose_name_plural = "Build Request Items"

    def __str__(self):
        return f"{self.item_name} x{self.quantity}"

    def get_effective_me(self):
        """Get the ME value to use for calculations"""
        if self.material_efficiency is not None:
            return self.material_efficiency
        return self.blueprint.material_efficiency


class MaterialRequirement(models.Model):
    """Calculated material requirements for a build request"""

    REQUIREMENT_TYPE_CHOICES = [
        ("RAW", "Raw Material"),
        ("COMPONENT", "Buildable Component"),
        ("REACTION", "Reaction Product"),
        ("COMPOSITE", "Composite Reaction"),
        ("INTERMEDIATE", "Intermediate Reaction"),
    ]

    build_request = models.ForeignKey(
        BuildRequest, on_delete=models.CASCADE, related_name="material_requirements"
    )
    eve_type_id = models.BigIntegerField()
    material_name = models.CharField(max_length=255)
    quantity_required = models.IntegerField(validators=[MinValueValidator(1)])
    requirement_type = models.CharField(max_length=20, choices=REQUIREMENT_TYPE_CHOICES)
    
    # If this is a buildable item, link to its blueprint
    blueprint = models.ForeignKey(
        Blueprint, on_delete=models.SET_NULL, null=True, blank=True
    )
    
    # Stock tracking
    quantity_in_stock = models.IntegerField(default=0)
    quantity_needed = models.IntegerField(default=0, help_text="After accounting for stock")
    
    # Pricing
    unit_price = models.DecimalField(
        max_digits=15, decimal_places=2, null=True, blank=True
    )
    total_cost = models.DecimalField(
        max_digits=15, decimal_places=2, null=True, blank=True
    )

    class Meta:
        ordering = ["requirement_type", "material_name"]
        unique_together = ("build_request", "eve_type_id")
        verbose_name = "Material Requirement"
        verbose_name_plural = "Material Requirements"

    def __str__(self):
        return f"{self.material_name} x{self.quantity_required} ({self.requirement_type})"

