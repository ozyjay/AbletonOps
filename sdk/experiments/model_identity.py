"""Normalize unordered metadata displayed by the local model registry."""


def normalized_identity(model):
    result = model.copy()
    parameters = result.get("parameters")
    if isinstance(parameters, str):
        result["parameters"] = "\n".join(sorted(parameters.splitlines()))
    capabilities = result.get("capabilities")
    if isinstance(capabilities, list):
        result["capabilities"] = sorted(capabilities)
    return result
