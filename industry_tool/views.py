"""App Views"""

# Standard Library
import logging

# Django
from django.contrib.auth.decorators import login_required, permission_required
from django.core.handlers.wsgi import WSGIRequest
from django.db.models import Sum, Q
from django.http import HttpResponse, JsonResponse, HttpResponseRedirect
from django.shortcuts import render, get_object_or_404, redirect
from django.views.decorators.http import require_http_methods
from django.contrib import messages

# Alliance Auth
from allianceauth.eveonline.models import EveCharacter
from allianceauth.authentication.models import CharacterOwnership
from allianceauth.framework.api.user import get_all_characters_from_user

# AA Industry Tool
from industry_tool.models import BuildJob, BuildClaim, StockItem, Blueprint, BuildRequest
from industry_tool.forms import BuildJobSubmissionForm, FitImportForm
from industry_tool.utils import MaterialBreakdown, RecursiveBOM
from industry_tool.services import BlueprintSyncService, BOMService

logger = logging.getLogger(__name__)


@login_required
@permission_required("industry_tool.basic_access")
def index(request: WSGIRequest) -> HttpResponse:
    """
    Index/Dashboard view
    :param request:
    :return:
    """
    # Calculate job statuses based on claims
    all_jobs = BuildJob.objects.filter(status__in=["APPROVED", "IN_PROGRESS", "COMPLETED"])
    
    job_statuses = []
    for job in all_jobs:
        if job.total_claimed_quantity == 0:
            display_status = "APPROVED"
        elif job.total_claimed_quantity < job.quantity:
            display_status = "CLAIMED"
        else:
            display_status = "CLAIMED"
        
        # Check if any claims are in progress
        if job.claims.filter(status="IN_PROGRESS").exists():
            display_status = "BUILDING"
        
        job_statuses.append({
            'job': job,
            'display_status': display_status
        })
    
    # Get user's build history/active claims
    user_claims = BuildClaim.objects.filter(claimed_by=request.user).select_related(
        'build_job', 'build_job__blueprint'
    ).order_by('-claimed_at')[:20]
    
    context = {
        "total_jobs": BuildJob.objects.filter(status="APPROVED").count(),
        "pending_approval": BuildJob.objects.filter(status="PENDING_APPROVAL").count(),
        "my_claims": BuildClaim.objects.filter(
            claimed_by=request.user, status__in=["ACTIVE", "IN_PROGRESS"]
        ).count(),
        "in_progress_jobs": BuildJob.objects.filter(status="IN_PROGRESS").count(),
        "recent_jobs": job_statuses[:10],
        "total_blueprints": Blueprint.objects.count(),
        "user_build_history": user_claims,
    }

    return render(request, "industry_tool/index.html", context)


@login_required
@permission_required("industry_tool.basic_access")
def blueprints_list(request: WSGIRequest) -> HttpResponse:
    """
    Display all available blueprints
    :param request:
    :return:
    """
    blueprints = Blueprint.objects.all().order_by("name")
    
    # Filter by blueprint type if specified
    bp_type = request.GET.get("type")
    if bp_type:
        blueprints = blueprints.filter(blueprint_type=bp_type)
    
    context = {
        "blueprints": blueprints,
        "blueprint_types": Blueprint.BLUEPRINT_TYPE_CHOICES,
        "selected_type": bp_type,
        "total_count": blueprints.count(),
    }

    return render(request, "industry_tool/blueprints_list.html", context)


@login_required
@permission_required("industry_tool.submit_job")
def submit_job(request: WSGIRequest) -> HttpResponse:
    """
    Submit a new build job
    :param request:
    :return:
    """
    if request.method == "POST":
        form = BuildJobSubmissionForm(request.POST)
        
        if form.is_valid():
            job = form.save(user=request.user)
            
            # Calculate initial BOM
            try:
                breakdown = RecursiveBOM(
                    job.blueprint, 
                    job.quantity,
                    me_level=job.blueprint.material_efficiency
                ).calculate()
                
                messages.success(
                    request, 
                    f"Job submitted successfully! Item: {job.item_name} x{job.quantity}"
                )
                
                return redirect("industry_tool:job_detail", job_id=job.id)
                
            except Exception as e:
                messages.error(request, f"Error calculating BOM: {e}")
                return redirect("industry_tool:submit_job")
    else:
        form = BuildJobSubmissionForm()

    context = {
        "form": form,
        "blueprints": Blueprint.objects.all().order_by("name"),
    }

    return render(request, "industry_tool/submit_job.html", context)


@login_required
@permission_required("industry_tool.submit_job")
def import_fit(request: WSGIRequest) -> HttpResponse:
    """
    Import fit in EFT or Janice format
    :param request:
    :return:
    """
    if request.method == "POST":
        form = FitImportForm(request.POST)
        
        if form.is_valid():
            fit_data = form.cleaned_data.get("fit_data")
            fit_format = form.cleaned_data.get("fit_format")
            quantity = form.cleaned_data.get("quantity")
            
            # TODO: Parse fit data and create multiple jobs
            messages.info(request, "Fit import feature coming soon")
            
            return redirect("industry_tool:submit_job")
    else:
        form = FitImportForm()

    context = {
        "form": form,
    }

    return render(request, "industry_tool/import_fit.html", context)


@login_required
@permission_required("industry_tool.view_bom")
def calculate_bom(request: WSGIRequest) -> HttpResponse:
    """
    Calculate Bill of Materials
    :param request:
    :return:
    """
    blueprint_id = request.GET.get("blueprint_id")
    quantity = request.GET.get("quantity", 1)
    me_level = request.GET.get("me", 0)
    
    breakdown = None
    blueprint = None
    
    if blueprint_id:
        try:
            blueprint = Blueprint.objects.get(id=blueprint_id)
            quantity = int(quantity)
            me_level = int(me_level)
            
            breakdown = RecursiveBOM(
                blueprint, 
                quantity,
                me_level=me_level
            ).calculate()
            
        except (Blueprint.DoesNotExist, ValueError) as e:
            messages.error(request, f"Error calculating BOM: {e}")

    context = {
        "blueprints": Blueprint.objects.all().order_by("name"),
        "blueprint": blueprint,
        "breakdown": breakdown,
        "quantity": quantity,
        "me_level": me_level,
    }

    return render(request, "industry_tool/calculate_bom.html", context)


@login_required
@permission_required("industry_tool.basic_access")
def job_detail(request: WSGIRequest, job_id: int) -> HttpResponse:
    """
    View job details and BOM
    :param request:
    :param job_id: Build job ID
    :return:
    """
    job = get_object_or_404(BuildJob, id=job_id)
    
    # Get materials and calculate totals
    materials = job.blueprint.materials.all()
    materials_with_totals = []
    
    for material in materials:
        total_qty = material.quantity * job.quantity
        materials_with_totals.append({
            'material': material,
            'per_unit': material.quantity,
            'total': total_qty
        })
    
    # Calculate BOM
    breakdown = RecursiveBOM(
        job.blueprint,
        job.quantity,
        me_level=job.blueprint.material_efficiency
    ).calculate()
    
    context = {
        "job": job,
        "breakdown": breakdown,
        "claims": job.claims.all(),
        "materials_with_totals": materials_with_totals,
    }

    return render(request, "industry_tool/job_detail.html", context)


@login_required
@permission_required("industry_tool.approve_job")
def jobs_pending_approval(request: WSGIRequest) -> HttpResponse:
    """
    View jobs pending approval
    :param request:
    :return:
    """
    pending_jobs = BuildJob.objects.filter(
        status="PENDING_APPROVAL"
    ).select_related("blueprint", "created_by").order_by("-created_at")

    context = {
        "pending_jobs": pending_jobs,
    }

    return render(request, "industry_tool/jobs_pending_approval.html", context)


@login_required
@permission_required("industry_tool.approve_job")
@require_http_methods(["POST"])
def approve_job(request: WSGIRequest, job_id: int) -> HttpResponse:
    """
    Approve a pending job
    :param request:
    :param job_id:
    :return:
    """
    from django.utils import timezone
    
    job = get_object_or_404(BuildJob, pk=job_id, status="PENDING_APPROVAL")
    
    job.status = "APPROVED"
    job.approved_by = request.user
    job.save()
    
    messages.success(request, f"Approved job: {job.item_name} x{job.quantity}")
    return redirect("industry_tool:jobs_pending_approval")


@login_required
@permission_required("industry_tool.approve_job")
@require_http_methods(["POST"])
def reject_job(request: WSGIRequest, job_id: int) -> HttpResponse:
    """
    Reject a pending job
    :param request:
    :param job_id:
    :return:
    """
    job = get_object_or_404(BuildJob, pk=job_id, status="PENDING_APPROVAL")
    
    job.status = "CANCELLED"
    job.save()
    
    messages.info(request, f"Rejected job: {job.item_name}")
    return redirect("industry_tool:jobs_pending_approval")


@login_required
@permission_required("industry_tool.claim_job")
def jobs_available(request: WSGIRequest) -> HttpResponse:
    """
    View available jobs for claiming
    :param request:
    :return:
    """
    approved_jobs = BuildJob.objects.filter(
        status="APPROVED"
    ).prefetch_related("claims").select_related("blueprint", "created_by")

    context = {
        "approved_jobs": approved_jobs,
    }

    return render(request, "industry_tool/jobs_available.html", context)


@login_required
@permission_required("industry_tool.claim_job")
@require_http_methods(["POST"])
def claim_job(request: WSGIRequest, job_id: int) -> HttpResponse:
    """
    Claim a job to build
    :param request:
    :param job_id:
    :return:
    """
    job = get_object_or_404(BuildJob, pk=job_id, status="APPROVED")
    
    try:
        # Check if user already has an active or in-progress claim on this job
        existing_claim = job.claims.filter(
            claimed_by=request.user,
            status__in=["ACTIVE", "IN_PROGRESS"]
        ).exists()
        
        if existing_claim:
            messages.error(request, "You already have a claim on this job")
            return redirect("industry_tool:jobs_available")
        
        quantity = int(request.POST.get("quantity", 1))
        lines = int(request.POST.get("lines", 1))
        
        if quantity < 1:
            messages.error(request, "Quantity must be at least 1")
            return redirect("industry_tool:jobs_available")
        
        if quantity > job.remaining_quantity:
            messages.error(request, "Cannot claim more than remaining quantity")
            return redirect("industry_tool:jobs_available")
        
        # Create the claim
        claim = BuildClaim.objects.create(
            build_job=job,
            claimed_by=request.user,
            quantity=quantity,
            lines_required=lines,
        )
        
        messages.success(
            request,
            f"Successfully claimed {quantity}x {job.item_name}! "
            f"Check 'My Claims' to track your progress."
        )
        
        return redirect("industry_tool:my_claims")
        
    except ValueError:
        messages.error(request, "Invalid quantity or lines value")
        return redirect("industry_tool:jobs_available")
    except Exception as e:
        logger.error(f"Error claiming job: {e}")
        messages.error(request, f"Error claiming job: {e}")
        return redirect("industry_tool:jobs_available")


@login_required
@permission_required("industry_tool.claim_job")
@require_http_methods(["POST"])
def claim_start(request: WSGIRequest, claim_id: int) -> HttpResponse:
    """
    Mark a claim as in progress
    :param request:
    :param claim_id:
    :return:
    """
    from django.utils import timezone
    
    claim = get_object_or_404(BuildClaim, pk=claim_id, claimed_by=request.user)
    
    if claim.status != "ACTIVE":
        messages.error(request, "Only active claims can be started")
        return redirect("industry_tool:my_claims")
    
    claim.status = "IN_PROGRESS"
    claim.started_at = timezone.now()
    claim.save()
    
    messages.success(request, f"Started building {claim.build_job.item_name}")
    return redirect("industry_tool:my_claims")


@login_required
@permission_required("industry_tool.claim_job")
@require_http_methods(["POST"])
def claim_complete(request: WSGIRequest, claim_id: int) -> HttpResponse:
    """
    Mark a claim as completed
    :param request:
    :param claim_id:
    :return:
    """
    from django.utils import timezone
    
    claim = get_object_or_404(BuildClaim, pk=claim_id, claimed_by=request.user)
    
    if claim.status != "IN_PROGRESS":
        messages.error(request, "Only in-progress claims can be completed")
        return redirect("industry_tool:my_claims")
    
    claim.status = "COMPLETED"
    claim.completed_at = timezone.now()
    claim.save()
    
    # Check if all claims for this job are completed
    job = claim.build_job
    remaining = job.claims.filter(status__in=["ACTIVE", "IN_PROGRESS"]).count()
    
    if remaining == 0:
        job.status = "COMPLETED"
        job.completed_at = timezone.now()
        job.save()
        messages.success(request, f"✓ Job complete! {job.item_name} x{job.quantity}")
    else:
        messages.success(
            request, 
            f"Completed {claim.quantity}x {job.item_name} ({remaining} claims remaining)"
        )
    
    return redirect("industry_tool:my_claims")


@login_required
@permission_required("industry_tool.claim_job")
def my_claims(request: WSGIRequest) -> HttpResponse:
    """
    View user's claimed build jobs
    :param request:
    :return:
    """
    claims = BuildClaim.objects.filter(claimed_by=request.user).select_related(
        "build_job"
    )

    context = {
        "claims": claims,
    }

    return render(request, "industry_tool/my_claims.html", context)


@login_required
@permission_required("industry_tool.manage_stock")
def stock_management(request: WSGIRequest) -> HttpResponse:
    """
    Manage stock levels
    :param request:
    :return:
    """
    stock_items = StockItem.objects.all().order_by("item_name")

    context = {
        "stock_items": stock_items,
    }

    return render(request, "industry_tool/stock_management.html", context)


@login_required
@permission_required("industry_tool.view_reports")
def reports(request: WSGIRequest) -> HttpResponse:
    """
    View reports and analytics
    :param request:
    :return:
    """
    context = {
        "text": "Reports and Analytics",
    }

    return render(request, "industry_tool/reports.html", context)


@login_required
@permission_required("industry_tool.basic_access")
def sync_blueprints(request: WSGIRequest) -> HttpResponse:
    """
    Sync blueprints from ESI using Alliance Auth token
    :param request:
    :return:
    """
    try:
        # Get user's characters via Alliance Auth API
        characters = get_all_characters_from_user(request.user, main_first=True)
        
        if not characters:
            messages.error(request, "No character found. Please link a character in Alliance Auth.")
            return redirect("industry_tool:index")
        
        # Use first (main) character
        main_char = characters[0]
        
        # Initialize sync service
        sync_service = BlueprintSyncService(request.user)
        
        # Try to sync character blueprints first
        count = 0
        char_errors = []
        corp_errors = []
        
        try:
            count, char_errors = sync_service.sync_char_blueprints(main_char.character_id)
            
            if count > 0:
                messages.success(
                    request,
                    f"Successfully synced {count} character blueprints from {main_char.character_name}!"
                )
                if char_errors:
                    for error in char_errors:
                        messages.warning(request, f"Character sync warning: {error}")
            
        except Exception as char_error:
            # Character sync failed - try corporation blueprints as fallback
            logger.warning(f"Character blueprint sync failed: {char_error}. Attempting corp sync...")
            
            try:
                corp_count, corp_errors = sync_service.sync_corp_blueprints(main_char.corporation_id)
                count = corp_count
                
                if corp_count > 0:
                    messages.success(
                        request,
                        f"Successfully synced {corp_count} corporation blueprints! "
                        f"(Character sync failed: {char_error})"
                    )
                    if corp_errors:
                        for error in corp_errors:
                            messages.warning(request, f"Corp sync warning: {error}")
                else:
                    messages.error(
                        request,
                        f"Could not sync character blueprints ({char_error}). "
                        f"Corp sync returned no blueprints. "
                        f"Make sure you have the proper ESI scopes (esi-characters.read_blueprints.v1)"
                    )
            except Exception as corp_error:
                messages.error(
                    request,
                    f"Both character and corporation blueprint syncs failed. "
                    f"Character error: {char_error}. Corp error: {corp_error}. "
                    f"Please ensure you have the required ESI scopes and re-authenticate if needed."
                )
        
        # After blueprint sync, automatically fetch BOM data for new blueprints
        if count > 0:
            try:
                bom_service = BOMService()
                blueprints_without_bom = Blueprint.objects.filter(
                    materials__isnull=True
                ).distinct()
                
                if blueprints_without_bom.exists():
                    messages.info(
                        request,
                        f"Fetching Bill of Materials for {blueprints_without_bom.count()} blueprints... "
                        f"This may take a minute."
                    )
                    
                    bom_success = 0
                    bom_errors = 0
                    
                    for blueprint in blueprints_without_bom:
                        try:
                            if bom_service.populate_blueprint_materials(blueprint):
                                bom_success += 1
                            else:
                                bom_errors += 1
                        except Exception as bom_error:
                            logger.warning(f"Error fetching BOM for {blueprint.name}: {bom_error}")
                            bom_errors += 1
                    
                    if bom_success > 0:
                        messages.success(
                            request,
                            f"Successfully fetched Bill of Materials for {bom_success} blueprints!"
                        )
                    if bom_errors > 0:
                        messages.warning(
                            request,
                            f"Failed to fetch BOM for {bom_errors} blueprints. "
                            f"You can retry using: python manage.py sync_blueprint_bom"
                        )
            except Exception as bom_error:
                logger.error(f"Error in automatic BOM sync: {bom_error}")
                messages.warning(
                    request,
                    f"Blueprint sync successful but BOM fetch encountered an error. "
                    f"You can retry using: python manage.py sync_blueprint_bom"
                )
        
        return redirect("industry_tool:blueprints_list")
        
    except Exception as e:
        messages.error(request, f"Unexpected error: {e}")
        return redirect("industry_tool:index")


# Build Request Views

@login_required
@permission_required("industry_tool.submit_job")
def build_request_list(request: WSGIRequest) -> HttpResponse:
    """List all build requests"""
    # Filter based on user permissions
    if request.user.has_perm("industry_tool.approve_job"):
        requests_list = BuildRequest.objects.all()
    else:
        requests_list = BuildRequest.objects.filter(created_by=request.user)
    
    context = {
        "build_requests": requests_list,
        "can_approve": request.user.has_perm("industry_tool.approve_job"),
    }
    
    return render(request, "industry_tool/build_requests/list.html", context)


@login_required
@permission_required("industry_tool.submit_job")
def build_request_create(request: WSGIRequest) -> HttpResponse:
    """Create a new build request"""
    from industry_tool.models import BuildRequest, IndustryStructure
    
    if request.method == "POST":
        name = request.POST.get("name")
        priority = request.POST.get("priority", "NORMAL")
        structure_id = request.POST.get("structure")
        notes = request.POST.get("notes", "")
        
        if not name:
            messages.error(request, "Build request name is required")
            return redirect("industry_tool:build_request_create")
        
        # Create the build request
        build_request = BuildRequest.objects.create(
            name=name,
            created_by=request.user,
            priority=priority,
            notes=notes,
            structure_id=structure_id if structure_id else None,
        )
        
        messages.success(request, f"Created build request: {name}")
        return redirect("industry_tool:build_request_detail", pk=build_request.pk)
    
    # GET request - show form
    context = {
        "structures": IndustryStructure.objects.all(),
    }
    
    return render(request, "industry_tool/build_requests/create.html", context)


@login_required
@permission_required("industry_tool.submit_job")
def build_request_detail(request: WSGIRequest, pk: int) -> HttpResponse:
    """View and manage a build request"""
    from industry_tool.models import BuildRequest
    from industry_tool.calculators import MaterialCalculator
    
    build_request = get_object_or_404(BuildRequest, pk=pk)
    
    # Check permissions
    if not request.user.has_perm("industry_tool.approve_job"):
        if build_request.created_by != request.user:
            messages.error(request, "You don't have permission to view this build request")
            return redirect("industry_tool:build_request_list")
    
    # Calculate materials if request has items
    materials_calculated = False
    if build_request.items.exists():
        calculator = MaterialCalculator(build_request)
        try:
            result = calculator.calculate_materials(recursive=True)
            materials_calculated = True
        except Exception as e:
            logger.error(f"Error calculating materials: {e}")
            messages.warning(request, f"Error calculating materials: {e}")
    
    context = {
        "build_request": build_request,
        "items": build_request.items.all(),
        "materials": build_request.material_requirements.all().order_by("requirement_type", "material_name"),
        "materials_calculated": materials_calculated,
        "can_edit": build_request.status in ["DRAFT", "PENDING_APPROVAL"],
        "can_approve": request.user.has_perm("industry_tool.approve_job"),
    }
    
    return render(request, "industry_tool/build_requests/detail.html", context)


@login_required
@permission_required("industry_tool.submit_job")
def build_request_add_item(request: WSGIRequest, pk: int) -> HttpResponse:
    """Add an item to a build request"""
    from industry_tool.models import BuildRequest, BuildRequestItem
    
    build_request = get_object_or_404(BuildRequest, pk=pk)
    
    # Check permissions
    if build_request.created_by != request.user and not request.user.has_perm("industry_tool.approve_job"):
        messages.error(request, "You don't have permission to edit this build request")
        return redirect("industry_tool:build_request_detail", pk=pk)
    
    if build_request.status not in ["DRAFT", "PENDING_APPROVAL"]:
        messages.error(request, "Cannot modify approved or completed requests")
        return redirect("industry_tool:build_request_detail", pk=pk)
    
    if request.method == "POST":
        blueprint_id = request.POST.get("blueprint_id")
        quantity = request.POST.get("quantity")
        me_override = request.POST.get("material_efficiency")
        
        try:
            blueprint = Blueprint.objects.get(pk=blueprint_id)
            quantity = int(quantity)
            
            if quantity < 1:
                messages.error(request, "Quantity must be at least 1")
                return redirect("industry_tool:build_request_add_item", pk=pk)
            
            # Create the item
            item = BuildRequestItem.objects.create(
                build_request=build_request,
                blueprint=blueprint,
                item_name=blueprint.produced_item_name,
                quantity=quantity,
                material_efficiency=int(me_override) if me_override else None,
            )
            
            messages.success(request, f"Added {blueprint.produced_item_name} x{quantity}")
            return redirect("industry_tool:build_request_detail", pk=pk)
            
        except Blueprint.DoesNotExist:
            messages.error(request, "Blueprint not found")
        except ValueError:
            messages.error(request, "Invalid quantity")
        except Exception as e:
            logger.error(f"Error adding item: {e}")
            messages.error(request, f"Error adding item: {e}")
    
    # GET request - show form
    context = {
        "build_request": build_request,
        "blueprints": Blueprint.objects.all().order_by("produced_item_name"),
    }
    
    return render(request, "industry_tool/build_requests/add_item.html", context)


@login_required
@permission_required("industry_tool.submit_job")
@require_http_methods(["POST"])
def build_request_remove_item(request: WSGIRequest, pk: int, item_id: int) -> HttpResponse:
    """Remove an item from a build request"""
    from industry_tool.models import BuildRequest, BuildRequestItem
    
    build_request = get_object_or_404(BuildRequest, pk=pk)
    item = get_object_or_404(BuildRequestItem, pk=item_id, build_request=build_request)
    
    # Check permissions
    if build_request.created_by != request.user and not request.user.has_perm("industry_tool.approve_job"):
        messages.error(request, "You don't have permission to edit this build request")
        return redirect("industry_tool:build_request_detail", pk=pk)
    
    if build_request.status not in ["DRAFT", "PENDING_APPROVAL"]:
        messages.error(request, "Cannot modify approved or completed requests")
        return redirect("industry_tool:build_request_detail", pk=pk)
    
    item_name = item.item_name
    item.delete()
    messages.success(request, f"Removed {item_name}")
    
    return redirect("industry_tool:build_request_detail", pk=pk)


@login_required
@permission_required("industry_tool.approve_job")
@require_http_methods(["POST"])
def build_request_approve(request: WSGIRequest, pk: int) -> HttpResponse:
    """Approve a build request"""
    from industry_tool.models import BuildRequest
    from django.utils import timezone
    
    build_request = get_object_or_404(BuildRequest, pk=pk)
    
    if build_request.status != "PENDING_APPROVAL":
        messages.error(request, "Only pending requests can be approved")
        return redirect("industry_tool:build_request_detail", pk=pk)
    
    build_request.status = "APPROVED"
    build_request.approved_by = request.user
    build_request.approved_at = timezone.now()
    build_request.save()
    
    messages.success(request, f"Approved build request: {build_request.name}")
    return redirect("industry_tool:build_request_detail", pk=pk)


@login_required
@permission_required("industry_tool.submit_job")
@require_http_methods(["POST"])
def build_request_submit_approval(request: WSGIRequest, pk: int) -> HttpResponse:
    """Submit a build request for approval"""
    from industry_tool.models import BuildRequest
    
    build_request = get_object_or_404(BuildRequest, pk=pk)
    
    # Check permissions
    if build_request.created_by != request.user:
        messages.error(request, "You can only submit your own requests")
        return redirect("industry_tool:build_request_detail", pk=pk)
    
    if build_request.status != "DRAFT":
        messages.error(request, "Only draft requests can be submitted")
        return redirect("industry_tool:build_request_detail", pk=pk)
    
    if not build_request.items.exists():
        messages.error(request, "Cannot submit empty build request")
        return redirect("industry_tool:build_request_detail", pk=pk)
    
    build_request.status = "PENDING_APPROVAL"
    build_request.save()
    
    messages.success(request, f"Submitted build request for approval: {build_request.name}")
    return redirect("industry_tool:build_request_detail", pk=pk)
