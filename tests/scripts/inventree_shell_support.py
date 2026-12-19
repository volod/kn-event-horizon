"""Fakes for the InvenTree shell helper tests: a vl-itree 2.x repository and stubbed tools."""

import json
import os
import stat
import subprocess
from pathlib import Path

from tests.garbage_guard import tmp_environment

ROOT = Path(__file__).resolve().parents[2]
SHARED = ROOT / "scripts" / "shared"
TOKEN = "inv-0123abcd.secretvalue-20261216"
RELEASE_TAG = "v9.9.9"
# A 2.1+ release: ITREE_UID and ITREE_GID name the data owner, and scripts/lib/verify.sh exists.
DEFAULTS = (
    "ITREE_DATA_DIR=.data\nITREE_INSTANCE=\nITREE_UID=\nITREE_GID=\nINVENTREE_DB_HOST_PORT=\n"
    "INVENTREE_HTTPS_PORT=8443\n"
)
VIEW_ROLES = {"part": ["view"], "part_category": ["view"], "purchase_order": ["view"], "bom": None}
HELPERS = (
    "common.sh",
    "inventree.sh",
    "inventree-local.sh",
    "inventree-release.sh",
    "inventree-stacks.sh",
    "inventree-testing.sh",
    "inventree-grant.sh",
)
GIT = ("git", "-c", "user.name=kn-test", "-c", "user.email=kn-test@example.invalid")

# docker records its arguments and the KN_* variables it forwards, and answers like the server;
# ps reports a running stack when KN_TEST_RUNNING is set, inspect names KN_TEST_PROJECT, and run
# deletes KN_TEST_RUN_DELETES as a root container would.
# curl answers the API calls; /api/user/me/ answers KN_TEST_ME_CODE as its HTTP status.
STUBS = r"""
docker() {
  printf 'docker|issue=%s|rights=%s|write=%s|%s\n' "${KN_ISSUE:-}" "${KN_RIGHTS:-}" \
    "${KN_WRITE_ROLES:-}" "$(printf '%s ' "$@" | tr '\n' ' ')" >>"$KN_TEST_CALLS"
  case "$1" in
    ps)
      if [[ "$*" == *--format* ]]; then
        printf '%s\n' "${KN_TEST_PS_PORTS:-}"
        return 0
      fi
      [ -z "${KN_TEST_RUNNING:-}" ] || echo 0123abcd
      return 0
      ;;
    inspect)
      case "$*" in
        *State.Running*) printf '%s\n' "${KN_TEST_SERVER_RUNNING:-true}"; return 0 ;;
        *Config.User*) printf '%s\n' "${KN_TEST_CONTAINER_USER:-}"; return 0 ;;
      esac
      printf '%s\n' "${KN_TEST_PROJECT:-kn-inventree-test}"
      return 0
      ;;
    run)
      [ -z "${KN_TEST_RUN_DELETES:-}" ] && return 0
      chmod -R u+w "$KN_TEST_RUN_DELETES" && command rm -rf "$KN_TEST_RUN_DELETES"
      return ;;
  esac
  [ "${KN_TEST_DOCKER_STATUS:-0}" = 0 ] || return 1
  if [ "${KN_ISSUE:-}" = 1 ] || [ -n "${KN_WRITE_ROLES:-}" ]; then
    printf 'KN_TOKEN=%s\n' "$KN_TEST_TOKEN"
  fi
  printf 'noise\nKN_ACCESS_OK\n'
}
curl() {
  printf 'curl|%s\n' "$*" >>"$KN_TEST_CALLS"
  local url="${*: -1}"
  case "$url" in
    */api/) printf '%s' "$KN_TEST_INFO" ;;
    */api/user/me/roles/) printf '%s' "$KN_TEST_ROLES" ;;
    */api/user/me/) printf '%s' "${KN_TEST_ME_CODE:-200}" ;;
  esac
}
"""
# The manifest readers, answering for the fake release instead of deploy/versions.yaml.
RELEASE_STUBS = r"""
kn_inventree_release_field() {
  case "$1" in
    tag) printf '%s\n' "$KN_TEST_PIN_TAG" ;;
    commit) printf '%s\n' "$KN_TEST_PIN_COMMIT" ;;
    repository) printf '%s\n' "$KN_TEST_PIN_REPOSITORY" ;;
    version) printf '1.7.6\n' ;;
    api) printf '570\n' ;;
  esac
}
kn_inventree_release_pins() {
  printf 'pins|%s\n' "$1" >>"$KN_TEST_CALLS"
  return "${KN_TEST_PINS_STATUS:-0}"
}
"""
# The launcher of the fake release records its directory and command; verify answers
# KN_TEST_VERIFY_STATUS.
LAUNCHER = (
    'printf "itree|%s|%s\\n" "$PWD" "$*" >>"$KN_TEST_CALLS"\n'
    'if [ "$1" = export-ca ]; then printf "CERT\\n" >"$2"; fi\n'
    'if [ "$1" = verify ]; then exit "${KN_TEST_VERIFY_STATUS:-0}"; fi\n'
    'exit "${KN_TEST_LAUNCHER_STATUS:-0}"\n'
)


def checkout(base: Path, defaults: str = DEFAULTS, launcher: str = LAUNCHER) -> Path:
    """A fake vl-itree 2.x git repository with the release tag RELEASE_TAG.

    It serves as the manifest repository that KN clones, or as a local checkout that a candidate
    names with VL_ITREE_SOURCE.
    """
    repo = base / "vl-itree"
    files = {
        "Makefile": "include make/stack.mk\n",
        "make/stack.mk": "up:\n",
        ".env.example": "# example\n",
        "scripts/itree.sh": launcher,
        "scripts/lib/config.sh": 'ITREE_SVC_SERVER="inventree-server"\n',
        "scripts/lib/verify.sh": "itree_verify() { :; }\n",
        "docker/versions.env": "INVENTREE_TAG=1.7.6\n",
        "docker/defaults.env": defaults,
        "docs/README.md": "not deployed\n",
    }
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    commit(repo, "release")
    subprocess.run([*GIT, "-C", str(repo), "tag", RELEASE_TAG], check=True)
    return repo


def pin(repo: Path) -> dict[str, str]:
    """The manifest pins the release tag of REPO, which is also the repository KN clones."""
    return {"KN_TEST_PIN_COMMIT": head(repo, RELEASE_TAG), "KN_TEST_PIN_REPOSITORY": str(repo)}


def git_state(repo: Path) -> tuple[str, ...]:
    """What KN must never change in a checkout: its files, index, HEAD and refs."""
    files = sorted(
        f"{path.relative_to(repo)}:{path.read_bytes().hex() if path.is_file() else ''}"
        for path in repo.rglob("*")
        if ".git" not in path.relative_to(repo).parts
    )
    git = [
        subprocess.run(
            [*GIT, "-C", str(repo), *command], check=True, capture_output=True, text=True
        ).stdout
        for command in (("status", "--porcelain", "--ignored"), ("show-ref", "--head"))
    ]
    return (*files, *git)


def commit(repo: Path, message: str) -> str:
    """Commit everything in a fake checkout and return the commit."""
    if not (repo / ".git").exists():
        subprocess.run([*GIT, "init", "-q", str(repo)], check=True)
    subprocess.run([*GIT, "-C", str(repo), "add", "-A"], check=True)
    subprocess.run([*GIT, "-C", str(repo), "commit", "-q", "-m", message], check=True)
    return head(repo, "HEAD")


def head(repo: Path, ref: str) -> str:
    return subprocess.run(
        [*GIT, "-C", str(repo), "rev-parse", f"{ref}^{{commit}}"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def run(
    tmp_path: Path, script: str, release_stubs: bool = True, **env: str
) -> subprocess.CompletedProcess[str]:
    """Run SCRIPT with the helpers, the fakes and a DATA_DIR under tmp_path.

    kn_load_env is not called: the checkout's .env wins over the environment, so its DATA_DIR and
    KN_INVENTREE_* would point the fakes at the host's real stacks, CA and tokens.
    """
    calls = tmp_path / "calls.log"
    calls.touch()
    environment = {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp_path),
        **tmp_environment(),
        "DATA_DIR": str(tmp_path / "data"),
        "KN_TEST_CALLS": str(calls),
        "KN_TEST_TOKEN": TOKEN,
        "KN_TEST_PIN_TAG": RELEASE_TAG,
        "KN_TEST_INFO": json.dumps({"apiVersion": 570, "version": "1.7.6"}),
        "KN_TEST_ROLES": json.dumps({"username": "kn-exchange", "roles": VIEW_ROLES}),
        **env,
    }
    sources = " ".join(f'source "{SHARED / name}";' for name in HELPERS)
    stubs = STUBS + (RELEASE_STUBS if release_stubs else "")
    return subprocess.run(
        ["bash", "-c", f"{sources}\n{stubs}\n{script}"],
        env=environment,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )


def calls(tmp_path: Path) -> list[str]:
    return (tmp_path / "calls.log").read_text().splitlines()


def mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)
