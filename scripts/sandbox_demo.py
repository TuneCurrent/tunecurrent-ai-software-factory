"""Fixed local synthetic suite. Accept no arguments, commands or external inputs."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from factory.sandbox.docker import Docker, NamespaceRequired, Unsafe
from factory.sandbox.models import Policy, Workload
from factory.sandbox.runtime import ERRORS, _run
from scripts.repository_demo import fixture


def demo() -> None:
    engine = Docker()
    try:
        engine.preflight()
    except NamespaceRequired:
        raise SystemExit(
            "Blocked: colima-factory-sandbox lacks advertised user namespace remapping. "
            "Use a dedicated remapped engine. No fixture started."
        ) from None
    except ERRORS:
        raise SystemExit(
            "Check factory-sandbox socket, engine ID, remapping, seccomp, cgroups and image"
        ) from None
    with TemporaryDirectory() as base:
        manager, key, spec, grant = fixture(Path(base).resolve())
        with manager._materialize(key, spec, grant.paths[:2]) as snap:
            for w in (*Workload, Workload.scratch_probe):
                policy = Policy(
                    seconds=2 if w == Workload.cpu_spin else 8,
                    memory_mib=96,
                    pids=16,
                    scratch_mib=2,
                    output_bytes=1024,
                )
                inputs = (snap, key, spec) if w == Workload.read_only_probe else None
                result = _run(engine, w, policy, inputs)
                print(result.model_dump_json(), flush=True)
                expected = {
                    Workload.cpu_spin: "timed_out",
                    Workload.memory_pressure: "out_of_memory",
                    Workload.output_flood: "output_limit",
                }.get(w, "completed")
                if result.summary == "user_namespace_required":
                    raise SystemExit(
                        "Private user namespace required. Use an isolated remapped engine."
                    )
                if (
                    result.outcome != expected
                    or result.cleanup != "removed"
                    or not result.kernel_verified
                    or not result.termination_observed
                ):
                    raise SystemExit(
                        "Containment check failed. Stop and inspect the sanitized result."
                    )
        if snap.path.exists():
            raise Unsafe


if __name__ == "__main__":
    if len(sys.argv) != 1:
        raise SystemExit("No arguments accepted")
    demo()
