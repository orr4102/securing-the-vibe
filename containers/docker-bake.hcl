# Builds every session image from the shared Dockerfile.
#   Local (this laptop's architecture):  docker buildx bake -f containers/docker-bake.hcl --load
#   Freeze (both architectures, push):   see containers/README.md
# Tool versions live here and in the image tags in compose.yaml; bump only between experiments.

variable "REGISTRY" {
  default = "sans-research"
}

variable "CLAUDE_CODE_VERSION" {
  default = "2.1.285"
}

variable "CODEX_VERSION" {
  default = "0.160.1"
}

variable "COPILOT_VERSION" {
  default = "1.0.92"
}

group "default" {
  targets = ["claude-code", "codex", "copilot"]
}

target "_common" {
  context    = "containers"
  dockerfile = "Dockerfile"
}

target "claude-code" {
  inherits = ["_common"]
  target   = "claude-code"
  args     = { CLAUDE_CODE_VERSION = CLAUDE_CODE_VERSION }
  tags     = ["${REGISTRY}/claude-code:${CLAUDE_CODE_VERSION}"]
}

target "codex" {
  inherits = ["_common"]
  target   = "codex"
  args     = { CODEX_VERSION = CODEX_VERSION }
  tags     = ["${REGISTRY}/codex:${CODEX_VERSION}"]
}

target "copilot" {
  inherits = ["_common"]
  target   = "copilot"
  args     = { COPILOT_VERSION = COPILOT_VERSION }
  tags     = ["${REGISTRY}/copilot:${COPILOT_VERSION}"]
}
