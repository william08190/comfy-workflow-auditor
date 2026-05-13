# Comfy Workflow Auditor

Audit ComfyUI workflow JSON files before you send them to a client, upload them
to a cloud runner, or import them on a clean machine.

The tool scans API prompt JSON and UI workflow JSON, then reports:

- referenced checkpoints, LoRAs, VAEs, ControlNets, CLIP files, and other model
  filenames
- referenced image, audio, and video assets
- node class counts
- custom or unknown node classes that may require extra custom-node installs
- prompt-like text fields that may need redaction before sharing
- model, asset, and node-class differences between two workflow files

It has no runtime dependencies outside the Python standard library.

## Why This Exists

ComfyUI workflows are easy to share but hard to run elsewhere. A JSON file may
depend on local model filenames, custom nodes, reference images, video helpers,
or cloud-specific paths. This CLI gives you a fast portability checklist before
you debug a broken import manually.

## Install

```bash
python3 -m pip install git+https://github.com/william08190/comfy-workflow-auditor.git
```

For local development:

```bash
git clone https://github.com/william08190/comfy-workflow-auditor.git
cd comfy-workflow-auditor
python3 -m pip install -e .
```

## Usage

Audit one workflow and print Markdown:

```bash
comfy-audit audit workflow.json
```

Write a Markdown report:

```bash
comfy-audit audit workflow.json -o workflow-audit.md
```

Write machine-readable JSON:

```bash
comfy-audit audit workflow.json --format json -o workflow-audit.json
```

Compare two workflows:

```bash
comfy-audit diff old-workflow.json new-workflow.json
```

Run the included sample:

```bash
python3 -m comfy_workflow_auditor.cli audit examples/sample_api_workflow.json
```

## Example Output

```markdown
# ComfyUI Workflow Audit: `examples/sample_api_workflow.json`

## Summary

- Format: `comfy-api-prompt`
- Nodes: `5`
- Unique node classes: `5`
- Model references: `2`
- Asset references: `1`
- Custom or unknown node classes: `1`

## Model References

- `cinematic-detail.safetensors`
- `sd_xl_base_1.0.safetensors`
```

## Notes

The custom-node detector is conservative. It compares node class names against a
small baseline of common built-in ComfyUI nodes and marks anything else as
`custom_or_unknown`. Treat that section as a review checklist, not proof of a
missing dependency.

## Development

```bash
python3 -m unittest discover -s tests
python3 -m comfy_workflow_auditor.cli audit examples/sample_api_workflow.json
python3 -m comfy_workflow_auditor.cli audit \
  examples/sample_api_workflow.json --format json
```

## Roadmap

- optional custom-node registry mapping
- HTML reports for client delivery
- workflow redaction command for prompts and local paths
- model-folder existence checks against a local ComfyUI install

## Paid Workflow Repair

If this catches a broken workflow but you still need a repair, open a GitHub
issue with the workflow JSON, the failing runner, and the error log. I can turn
repeatable ComfyUI, RunningHub, or cloud-runner failures into fixed workflow
files and a verification report.
