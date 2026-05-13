"""Core workflow parsing and reporting."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


MODEL_EXTENSIONS = {
    ".bin",
    ".ckpt",
    ".gguf",
    ".json",
    ".onnx",
    ".pt",
    ".pth",
    ".safetensors",
}

ASSET_EXTENSIONS = {
    ".apng",
    ".avi",
    ".flac",
    ".gif",
    ".jpeg",
    ".jpg",
    ".m4a",
    ".mov",
    ".mp3",
    ".mp4",
    ".ogg",
    ".png",
    ".wav",
    ".webm",
    ".webp",
}

MODEL_KEYS = {
    "audio_model",
    "bert_name",
    "checkpoint",
    "ckpt",
    "ckpt_name",
    "clip_name",
    "clip_vision_name",
    "control_net_name",
    "controlnet_name",
    "diffusion_model_name",
    "embeddings",
    "gligen_name",
    "ipadapter_file",
    "lora",
    "lora_name",
    "model",
    "model_name",
    "style_model_name",
    "unet_name",
    "upscale_model_name",
    "vae",
    "vae_name",
}

ASSET_KEYS = {
    "audio",
    "audio_path",
    "image",
    "image_path",
    "init_image",
    "mask",
    "reference_image",
    "source",
    "video",
    "video_path",
}

# A practical baseline of common built-in ComfyUI nodes. Unknown means "review
# this node", not proof that the custom node is missing.
KNOWN_CORE_CLASSES = {
    "BasicScheduler",
    "CLIPLoader",
    "CLIPSetLastLayer",
    "CLIPTextEncode",
    "ConditioningAverage",
    "ConditioningCombine",
    "ConditioningConcat",
    "ConditioningSetArea",
    "CheckpointLoaderSimple",
    "ControlNetApply",
    "ControlNetApplyAdvanced",
    "ControlNetLoader",
    "CropImage",
    "DualCLIPLoader",
    "EmptyImage",
    "EmptyLatentImage",
    "FreeU",
    "ImageScale",
    "ImageScaleBy",
    "InvertMask",
    "KSampler",
    "KSamplerAdvanced",
    "LatentComposite",
    "LatentCrop",
    "LatentFlip",
    "LatentFromBatch",
    "LatentRotate",
    "LoadImage",
    "LoadImageMask",
    "LoraLoader",
    "Note",
    "PreviewImage",
    "RepeatLatentBatch",
    "SaveImage",
    "SolidMask",
    "UNETLoader",
    "VAEDecode",
    "VAEDecodeTiled",
    "VAEEncode",
    "VAEEncodeForInpaint",
    "VAEEncodeTiled",
    "VAELoader",
}


@dataclass(frozen=True)
class NodeInfo:
    """A normalized view of a ComfyUI node."""

    node_id: str
    class_type: str
    inputs: dict[str, Any]
    widgets: list[Any]


def audit_workflow(workflow: dict[str, Any], source: str = "<memory>") -> dict[str, Any]:
    """Return a portability audit report for a workflow JSON object."""

    nodes = list(iter_nodes(workflow))
    class_counts = Counter(node.class_type for node in nodes)
    model_refs: dict[str, set[str]] = defaultdict(set)
    asset_refs: dict[str, set[str]] = defaultdict(set)
    prompt_text_nodes: list[dict[str, str]] = []

    for node in nodes:
        for path, value in iter_values(node.inputs):
            classify_reference(value, path, node, model_refs, asset_refs)
            if is_prompt_like(path, value):
                prompt_text_nodes.append(
                    {
                        "node_id": node.node_id,
                        "class_type": node.class_type,
                        "input": path,
                        "preview": preview_text(value),
                    }
                )

        for index, value in enumerate(node.widgets):
            path = f"widgets[{index}]"
            classify_reference(value, path, node, model_refs, asset_refs)
            if is_prompt_like(path, value):
                prompt_text_nodes.append(
                    {
                        "node_id": node.node_id,
                        "class_type": node.class_type,
                        "input": path,
                        "preview": preview_text(value),
                    }
                )

    unknown_classes = sorted(
        class_type
        for class_type in class_counts
        if class_type not in KNOWN_CORE_CLASSES
    )

    return {
        "source": source,
        "format": detect_format(workflow),
        "node_count": len(nodes),
        "node_classes": dict(sorted(class_counts.items())),
        "custom_or_unknown_node_classes": unknown_classes,
        "model_references": flatten_refs(model_refs),
        "asset_references": flatten_refs(asset_refs),
        "prompt_text_nodes": prompt_text_nodes,
    }


def diff_reports(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    """Return additions/removals between two audit reports."""

    left_models = {entry["value"] for entry in left["model_references"]}
    right_models = {entry["value"] for entry in right["model_references"]}
    left_assets = {entry["value"] for entry in left["asset_references"]}
    right_assets = {entry["value"] for entry in right["asset_references"]}
    left_classes = set(left["node_classes"])
    right_classes = set(right["node_classes"])

    return {
        "left": left["source"],
        "right": right["source"],
        "models_added": sorted(right_models - left_models),
        "models_removed": sorted(left_models - right_models),
        "assets_added": sorted(right_assets - left_assets),
        "assets_removed": sorted(left_assets - right_assets),
        "node_classes_added": sorted(right_classes - left_classes),
        "node_classes_removed": sorted(left_classes - right_classes),
    }


def iter_nodes(workflow: dict[str, Any]) -> Iterable[NodeInfo]:
    """Yield normalized nodes from API prompt or UI workflow JSON."""

    if isinstance(workflow.get("prompt"), dict):
        yield from iter_nodes(workflow["prompt"])
        return

    if isinstance(workflow.get("workflow"), dict):
        yield from iter_nodes(workflow["workflow"])
        return

    nodes = workflow.get("nodes")
    if isinstance(nodes, list):
        for raw in nodes:
            if not isinstance(raw, dict):
                continue
            yield NodeInfo(
                node_id=str(raw.get("id", "")),
                class_type=str(raw.get("type") or raw.get("class_type") or "Unknown"),
                inputs=normalize_ui_inputs(raw.get("inputs", [])),
                widgets=list(raw.get("widgets_values") or []),
            )
        return

    for key, raw in workflow.items():
        if not isinstance(raw, dict) or "class_type" not in raw:
            continue
        yield NodeInfo(
            node_id=str(key),
            class_type=str(raw.get("class_type") or "Unknown"),
            inputs=dict(raw.get("inputs") or {}),
            widgets=[],
        )


def detect_format(workflow: dict[str, Any]) -> str:
    if isinstance(workflow.get("nodes"), list):
        return "comfy-ui-workflow"
    if isinstance(workflow.get("prompt"), dict):
        return f"wrapped-{detect_format(workflow['prompt'])}"
    if any(isinstance(value, dict) and "class_type" in value for value in workflow.values()):
        return "comfy-api-prompt"
    return "unknown-json"


def normalize_ui_inputs(inputs: Any) -> dict[str, Any]:
    if not isinstance(inputs, list):
        return {}
    normalized: dict[str, Any] = {}
    for item in inputs:
        if isinstance(item, dict) and "name" in item:
            normalized[str(item["name"])] = item.get("link")
    return normalized


def iter_values(value: Any, prefix: str = "") -> Iterable[tuple[str, Any]]:
    if isinstance(value, dict):
        for key, nested in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            yield from iter_values(nested, path)
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            path = f"{prefix}[{index}]"
            yield from iter_values(nested, path)
    else:
        yield prefix, value


def classify_reference(
    value: Any,
    path: str,
    node: NodeInfo,
    model_refs: dict[str, set[str]],
    asset_refs: dict[str, set[str]],
) -> None:
    if not isinstance(value, str) or not value.strip():
        return

    cleaned = value.strip()
    key = path.rsplit(".", 1)[-1].lower()
    suffix = Path(cleaned.split("?", 1)[0]).suffix.lower()

    location = f"{node.node_id}:{node.class_type}:{path}"
    if key in MODEL_KEYS or suffix in MODEL_EXTENSIONS:
        model_refs[cleaned].add(location)
    elif key in ASSET_KEYS or suffix in ASSET_EXTENSIONS:
        asset_refs[cleaned].add(location)


def is_prompt_like(path: str, value: Any) -> bool:
    if not isinstance(value, str):
        return False
    lower_path = path.lower()
    if len(value.strip()) < 20:
        return False
    return any(token in lower_path for token in ("prompt", "text", "caption"))


def preview_text(value: str, limit: int = 120) -> str:
    collapsed = " ".join(value.split())
    if len(collapsed) <= limit:
        return collapsed
    return f"{collapsed[: limit - 3]}..."


def flatten_refs(refs: dict[str, set[str]]) -> list[dict[str, Any]]:
    return [
        {"value": value, "locations": sorted(locations)}
        for value, locations in sorted(refs.items())
    ]


def format_markdown(report: dict[str, Any]) -> str:
    """Render an audit report or diff report as Markdown."""

    if "models_added" in report:
        return format_diff_markdown(report)

    lines = [
        f"# ComfyUI Workflow Audit: `{report['source']}`",
        "",
        "## Summary",
        "",
        f"- Format: `{report['format']}`",
        f"- Nodes: `{report['node_count']}`",
        f"- Unique node classes: `{len(report['node_classes'])}`",
        f"- Model references: `{len(report['model_references'])}`",
        f"- Asset references: `{len(report['asset_references'])}`",
        f"- Custom or unknown node classes: `{len(report['custom_or_unknown_node_classes'])}`",
        "",
        "## Model References",
        "",
    ]
    lines.extend(format_reference_lines(report["model_references"]))
    lines.extend(["", "## Asset References", ""])
    lines.extend(format_reference_lines(report["asset_references"]))
    lines.extend(["", "## Custom Or Unknown Node Classes", ""])
    if report["custom_or_unknown_node_classes"]:
        lines.extend(f"- `{value}`" for value in report["custom_or_unknown_node_classes"])
    else:
        lines.append("- None detected against the built-in baseline.")
    lines.extend(["", "## Node Class Counts", ""])
    lines.extend(
        f"- `{class_type}`: {count}"
        for class_type, count in sorted(report["node_classes"].items())
    )

    if report["prompt_text_nodes"]:
        lines.extend(["", "## Prompt-Like Text Fields", ""])
        for entry in report["prompt_text_nodes"]:
            lines.append(
                f"- `{entry['node_id']}` `{entry['class_type']}` `{entry['input']}`: "
                f"{entry['preview']}"
            )

    lines.append("")
    return "\n".join(lines)


def format_reference_lines(entries: list[dict[str, Any]]) -> list[str]:
    if not entries:
        return ["- None detected."]
    lines: list[str] = []
    for entry in entries:
        lines.append(f"- `{entry['value']}`")
        for location in entry["locations"]:
            lines.append(f"  - `{location}`")
    return lines


def format_diff_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# ComfyUI Workflow Diff: `{report['left']}` -> `{report['right']}`",
        "",
    ]
    for title, key in (
        ("Models Added", "models_added"),
        ("Models Removed", "models_removed"),
        ("Assets Added", "assets_added"),
        ("Assets Removed", "assets_removed"),
        ("Node Classes Added", "node_classes_added"),
        ("Node Classes Removed", "node_classes_removed"),
    ):
        lines.extend([f"## {title}", ""])
        values = report[key]
        if values:
            lines.extend(f"- `{value}`" for value in values)
        else:
            lines.append("- None.")
        lines.append("")
    return "\n".join(lines)
