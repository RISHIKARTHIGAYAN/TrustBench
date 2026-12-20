"""FastAPI route definitions."""

import uuid

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response

from app.core.auth import AuthContext, get_current_user, require_workspace_permission
from app.core.config import Settings, get_settings
from app.services.report_service import (
    build_experiment_csv,
    build_experiment_json,
    build_experiment_pdf,
)
from app.core.rate_limit import SlidingWindowRateLimiter, get_client_ip
from app.engines.ocr import get_ocr_registry
from app.schemas.common import ErrorResponse, HealthResponse
from app.schemas.experiments import (
    ExperimentCompareResponse,
    ExperimentDetailResponse,
    ExperimentResultItemSchema,
    ExperimentRunRequest,
    ExperimentSummaryResponse,
)
from app.schemas.ocr import OCRAnalyzeResponse
from app.schemas.quality import QualityAnalysisResponse
from app.schemas.scenarios import ScenarioPreviewResponse
from app.services.analysis_service import analyze_uploaded_image, preview_scenario
from app.services.benchmark_service import (
    analyze_image_ocr,
    compare_stored_experiments,
    get_experiment_store,
    run_and_persist_experiment,
    run_benchmark_with_dataset,
)
from app.utils.image_io import ImageValidationError
from app.core.db import ExperimentStore

router = APIRouter()

ocr_rate_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60)
benchmark_rate_limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=60)


def limit_ocr_requests(request: Request, settings: Settings = Depends(get_settings)) -> None:
    ocr_rate_limiter.check(get_client_ip(request, trust_proxy_headers=settings.trust_proxy_headers))


def limit_benchmark_requests(request: Request, settings: Settings = Depends(get_settings)) -> None:
    benchmark_rate_limiter.check(get_client_ip(request, trust_proxy_headers=settings.trust_proxy_headers))


@router.get("/health", response_model=HealthResponse, tags=["System"])
def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return service health status."""
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
    )


@router.post(
    "/api/v1/quality/analyze",
    response_model=QualityAnalysisResponse,
    responses={
        400: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
    },
    dependencies=[Depends(limit_ocr_requests)],
    tags=["Quality Engine"],
)
async def analyze_quality_endpoint(
    file: UploadFile = File(..., description="Image file to analyze (PNG, JPEG, WEBP, BMP)."),
    settings: Settings = Depends(get_settings),
) -> QualityAnalysisResponse:
    """Analyze image quality using configurable computer-vision heuristics."""
    raw_bytes = await file.read()
    try:
        result = analyze_uploaded_image(raw_bytes, settings)
    except ImageValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return QualityAnalysisResponse(**result)


@router.post(
    "/api/v1/scenarios/preview",
    response_model=ScenarioPreviewResponse,
    responses={
        400: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
    },
    dependencies=[Depends(limit_ocr_requests)],
    tags=["Scenario Engine"],
)
async def preview_scenario_endpoint(
    file: UploadFile = File(..., description="Source image file (PNG, JPEG, WEBP, BMP)."),
    scenario_type: str = Form(..., description="Transformation type."),
    params: str = Form("{}", description="JSON object of transformation parameters."),
    seed: int = Form(42, description="Deterministic random seed."),
    input_id: str | None = Form(None, description="Optional caller-provided input identifier."),
    settings: Settings = Depends(get_settings),
) -> ScenarioPreviewResponse:
    """Apply a controlled, reproducible capture-condition transformation."""
    raw_bytes = await file.read()
    try:
        result = preview_scenario(
            raw_bytes,
            scenario_type=scenario_type,
            params_json=params,
            seed=seed,
            input_id=input_id,
            settings=settings,
        )
    except ImageValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return ScenarioPreviewResponse(**result)


@router.get("/api/v1/ocr/engines", tags=["OCR Engine"])
def list_ocr_engines_endpoint() -> list[dict]:
    """List registered OCR engines with availability, version, and default configuration."""
    return get_ocr_registry().list_engines()


@router.get("/api/v1/ocr/engines/{engine_id}", tags=["OCR Engine"])
def get_ocr_engine_endpoint(engine_id: str) -> dict:
    """Retrieve details for a specific registered OCR engine."""
    info = get_ocr_registry().get_engine_info(engine_id.strip().lower())
    if info is None:
        raise HTTPException(status_code=404, detail=f"OCR engine '{engine_id}' not found.")
    return info


@router.post(
    "/api/v1/ocr/analyze",
    response_model=OCRAnalyzeResponse,
    responses={
        400: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
    },
    dependencies=[Depends(limit_ocr_requests)],
    tags=["OCR Engine"],
)
async def analyze_ocr_endpoint(
    file: UploadFile = File(..., description="Document image file (PNG, JPEG, WEBP, BMP)."),
    ocr_model: str = Form("rapidocr", description="OCR adapter name."),
    settings: Settings = Depends(get_settings),
) -> OCRAnalyzeResponse:
    """Run OCR text extraction on an uploaded document image."""
    raw_bytes = await file.read()
    try:
        result = analyze_image_ocr(raw_bytes, model_name=ocr_model, settings=settings)
    except ImageValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return OCRAnalyzeResponse(**result)


@router.post(
    "/api/v1/experiments/run",
    response_model=ExperimentDetailResponse,
    responses={422: {"model": ErrorResponse}, 429: {"model": ErrorResponse}},
    dependencies=[Depends(limit_benchmark_requests)],
    tags=["Experiments"],
)
def run_experiment_endpoint(
    payload: ExperimentRunRequest,
    auth: AuthContext = Depends(require_workspace_permission("benchmarks:run")),
    settings: Settings = Depends(get_settings),
) -> ExperimentDetailResponse:
    """Run a reproducible synthetic KYC OCR robustness benchmark."""
    store = get_experiment_store(settings)
    if payload.dataset_id and store.get_dataset(payload.dataset_id, workspace_id=auth.workspace_id) is None:
        raise HTTPException(status_code=404, detail=f"Dataset '{payload.dataset_id}' not found.")
    scenarios = [s.model_dump() for s in payload.scenarios] if payload.scenarios else None
    try:
        if payload.dataset_id:
            experiment = run_benchmark_with_dataset(
                ocr_model=payload.ocr_model,
                dataset_id=payload.dataset_id,
                version=payload.dataset_version or "1.0.0",
                sample_count=payload.sample_count,
                seed=payload.seed,
                scenarios=scenarios,
                settings=settings,
            )
        else:
            experiment = run_and_persist_experiment(
                ocr_model=payload.ocr_model,
                sample_count=payload.sample_count,
                seed=payload.seed,
                scenarios=scenarios,
                settings=settings,
            )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    store.set_experiment_workspace(experiment["experiment_id"], auth.workspace_id)
    return ExperimentDetailResponse(**experiment)


@router.get(
    "/api/v1/experiments",
    response_model=list[ExperimentSummaryResponse],
    tags=["Experiments"],
)
def list_experiments_endpoint(
    limit: int = Query(50, ge=1, le=200),
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[ExperimentSummaryResponse]:
    """List persisted benchmark experiments."""
    store = get_experiment_store(settings)
    return [
        ExperimentSummaryResponse(**exp)
        for exp in store.list_experiments(limit=limit, workspace_id=auth.workspace_id)
    ]


@router.get(
    "/api/v1/experiments/compare",
    response_model=ExperimentCompareResponse,
    responses={404: {"model": ErrorResponse}},
    tags=["Experiments"],
)
def compare_experiments_endpoint(
    baseline_id: str = Query(..., description="Baseline experiment ID."),
    candidate_id: str = Query(..., description="Candidate experiment ID."),
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> ExperimentCompareResponse:
    """Compare two persisted experiments."""
    store = get_experiment_store(settings)
    if (
        store.get_experiment(baseline_id, workspace_id=auth.workspace_id) is None
        or store.get_experiment(candidate_id, workspace_id=auth.workspace_id) is None
    ):
        raise HTTPException(status_code=404, detail="Experiment not found.")
    try:
        comparison = compare_stored_experiments(baseline_id, candidate_id, settings)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return ExperimentCompareResponse(**comparison)


@router.get(
    "/api/v1/experiments/{experiment_id}",
    response_model=ExperimentDetailResponse,
    responses={404: {"model": ErrorResponse}},
    tags=["Experiments"],
)
def get_experiment_endpoint(
    experiment_id: str,
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> ExperimentDetailResponse:
    """Retrieve metadata and aggregated metrics for a single experiment."""
    store = get_experiment_store(settings)
    exp = store.get_experiment(experiment_id, workspace_id=auth.workspace_id)
    if exp is None:
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")
    return ExperimentDetailResponse(**exp)


@router.get(
    "/api/v1/experiments/{experiment_id}/results",
    response_model=list[ExperimentResultItemSchema],
    responses={404: {"model": ErrorResponse}},
    tags=["Experiments"],
)
def get_experiment_results_endpoint(
    experiment_id: str,
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[ExperimentResultItemSchema]:
    """Retrieve per-sample, per-scenario results for an experiment."""
    store = get_experiment_store(settings)
    if store.get_experiment(experiment_id, workspace_id=auth.workspace_id) is None:
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")
    return [
        ExperimentResultItemSchema(**r)
        for r in store.get_experiment_results(experiment_id, workspace_id=auth.workspace_id)
    ]

@router.get("/api/v1/datasets/{dataset_id}", response_model=dict, tags=["Dataset"])
def get_dataset_endpoint(
    dataset_id: str,
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict:
    store = ExperimentStore(settings.database_path)
    result = store.get_dataset(dataset_id, workspace_id=auth.workspace_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found.")
    return result


@router.post("/api/v1/datasets", response_model=dict, tags=["Dataset"])
def create_dataset_endpoint(
    payload: dict,
    auth: AuthContext = Depends(require_workspace_permission("datasets:write")),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Create a new synthetic dataset."""
    store = ExperimentStore(settings.database_path)
    dataset_id = payload.get("dataset_id", str(uuid.uuid4()))
    result = store.create_dataset(
        dataset_id=dataset_id,
        name=payload["name"],
        description=payload.get("description"),
        category=payload.get("category"),
        provenance_metadata=payload.get("provenance_metadata", {"type": "synthetic"}),
    )
    store.set_dataset_workspace(result["dataset_id"], auth.workspace_id)
    return result

@router.get("/api/v1/datasets", response_model=list[dict], tags=["Dataset"])
def list_datasets_endpoint(
    limit: int = Query(50, ge=1, le=200),
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict]:
    """List datasets with pagination."""
    store = ExperimentStore(settings.database_path)
    return store.list_datasets(limit=limit, workspace_id=auth.workspace_id)

@router.get("/api/v1/datasets/{dataset_id}/versions", response_model=list[dict], tags=["Dataset"])
def list_dataset_versions_endpoint(
    dataset_id: str,
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict]:
    """List all versions for a dataset."""
    store = ExperimentStore(settings.database_path)
    if store.get_dataset(dataset_id, workspace_id=auth.workspace_id) is None:
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found.")
    return store.list_dataset_versions(dataset_id)

@router.get("/api/v1/datasets/{dataset_id}/versions/{version}", response_model=dict, tags=["Dataset"])
def get_dataset_version_endpoint(
    dataset_id: str,
    version: str,
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Retrieve a specific dataset version details."""
    store = ExperimentStore(settings.database_path)
    if store.get_dataset(dataset_id, workspace_id=auth.workspace_id) is None:
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found.")
    result = store.get_dataset_version(dataset_id, version)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Dataset version {version} not found for dataset {dataset_id}")
    return result

@router.get("/api/v1/datasets/{dataset_id}/samples", response_model=list[dict], tags=["Dataset"])
def list_dataset_samples_endpoint(
    dataset_id: str,
    version: str | None = Query(None),
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> list[dict]:
    """List samples for a dataset version. If version is omitted, returns samples from the latest version."""
    store = ExperimentStore(settings.database_path)
    if store.get_dataset(dataset_id, workspace_id=auth.workspace_id) is None:
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found.")
    return store.list_dataset_samples(dataset_id, version)

@router.post("/api/v1/datasets/{dataset_id}/samples", response_model=dict, tags=["Dataset"])
def add_dataset_samples_endpoint(
    dataset_id: str,
    version_number: str = Query(...),
    samples: str = Body(...),
    auth: AuthContext = Depends(require_workspace_permission("datasets:write")),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Add samples to a dataset version."""
    import json
    store = ExperimentStore(settings.database_path)
    if store.get_dataset(dataset_id, workspace_id=auth.workspace_id) is None:
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found.")
    sample_list = json.loads(samples)
    result = store.add_samples(dataset_id, version_number, sample_list)
    return result

@router.post("/api/v1/datasets/{dataset_id}/export/{version}", response_model=dict, tags=["Dataset"])
def export_dataset_version_endpoint(
    dataset_id: str,
    version: str,
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Export a dataset version as a manifest."""
    store = ExperimentStore(settings.database_path)
    if store.get_dataset(dataset_id, workspace_id=auth.workspace_id) is None:
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found.")
    manifest = store.export_dataset_version(dataset_id, version)
    return manifest


@router.get("/api/v1/experiments/{experiment_id}/report/pdf", tags=["Reports"])
def download_experiment_pdf(
    experiment_id: str,
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Download a reproducible PDF benchmark report for an experiment."""
    store = get_experiment_store(settings)
    exp = store.get_experiment(experiment_id, workspace_id=auth.workspace_id)
    if exp is None:
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")
    pdf_bytes = build_experiment_pdf(exp)
    safe_id = "".join(c for c in experiment_id if c.isalnum() or c in ("-", "_")) or "report"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="trustbench-{safe_id}.pdf"'},
    )


@router.get("/api/v1/experiments/{experiment_id}/report/csv", tags=["Reports"])
def download_experiment_csv(
    experiment_id: str,
    scope: str = Query("scenarios", pattern="^(summary|scenarios|fields|samples)$"),
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Download a UTF-8 CSV export for an experiment."""
    store = get_experiment_store(settings)
    exp = store.get_experiment(experiment_id, workspace_id=auth.workspace_id)
    if exp is None:
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")
    results = store.get_experiment_results(experiment_id, workspace_id=auth.workspace_id) if scope == "samples" else []
    csv_text = build_experiment_csv(exp, results, scope=scope)
    safe_id = "".join(c for c in experiment_id if c.isalnum() or c in ("-", "_")) or "export"
    return Response(
        content=csv_text.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="trustbench-{safe_id}-{scope}.csv"'},
    )


@router.get("/api/v1/experiments/{experiment_id}/export/json", tags=["Reports"])
def download_experiment_json(
    experiment_id: str,
    auth: AuthContext = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> JSONResponse:
    """Download a versioned JSON export for an experiment."""
    store = get_experiment_store(settings)
    exp = store.get_experiment(experiment_id, workspace_id=auth.workspace_id)
    if exp is None:
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")
    results = store.get_experiment_results(experiment_id, workspace_id=auth.workspace_id)
    payload = build_experiment_json(exp, results)
    safe_id = "".join(c for c in experiment_id if c.isalnum() or c in ("-", "_")) or "export"
    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": f'attachment; filename="trustbench-{safe_id}.json"'},
    )
