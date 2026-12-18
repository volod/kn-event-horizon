# shellcheck shell=bash
# A vl-itree (2.x) stack on this host: prepare its .env, and give KN view-only access to it.
# Source scripts/shared/common.sh and scripts/shared/inventree.sh, and run kn_load_env first.
# The development and test profiles are in scripts/shared/inventree-stacks.sh.
# Guide: docs/guide/inventree-instance.md.

KN_INVENTREE_LOCAL_BIND="127.0.0.1"
# The host name that named stacks had before each got its own, which an instance profile needs.
KN_INVENTREE_OLD_STACK_HOST="localhost"
KN_INVENTREE_DB_PASSWORD_BYTES=32
# The read-only API account and its group. A separate node's owner creates them by hand.
KN_INVENTREE_USER="kn-exchange"
KN_INVENTREE_GROUP="kn-read"
# The roles the account may view: BASE_ROLES of kn.interchange.inventree.access.
KN_INVENTREE_VIEW_ROLES="part_category part purchase_order"
# Files a vl-itree checkout must have.
KN_INVENTREE_CHECKOUT_FILES="scripts/itree.sh scripts/lib/config.sh docker/versions.env docker/defaults.env"
# Present from vl-itree 2.1.0: "verify" checks the API and the web UI over the site URL.
KN_INVENTREE_VERIFY_FILE="scripts/lib/verify.sh"
# vl-itree's container name prefix of the default instance; a named instance replaces it.
KN_INVENTREE_DEFAULT_PREFIX="inventree"

# Where the vl-itree checkout is when nothing says otherwise: beside the KN checkout.
KN_VL_ITREE_DIR_DEFAULT="../vl-itree"

# kn_inventree_checkout [DIR]: print the absolute path of the vl-itree checkout on this host. DIR,
# which must be absolute, wins over KN_VL_ITREE_DIR, which resolves from the project root.
kn_inventree_checkout() {
  local dir="${1:-}" file
  if [ -z "$dir" ]; then
    dir="$(kn_resolve_path "${KN_VL_ITREE_DIR:-$KN_VL_ITREE_DIR_DEFAULT}")"
  elif [ "${dir#/}" = "$dir" ]; then
    echo "ERROR: VL_ITREE_DIR must be an absolute path, got '$dir'" >&2
    return 1
  fi
  for file in $KN_INVENTREE_CHECKOUT_FILES; do
    if [ ! -f "$dir/$file" ]; then
      echo "ERROR: $dir is not a vl-itree checkout (missing $file). Set KN_VL_ITREE_DIR in .env," \
        "or clone it there (docs/guide/inventree-instance.md)" >&2
      return 1
    fi
  done
  (cd "$dir" && pwd)
}

# True when the checkout's defaults know KEY (ITREE_INSTANCE, INVENTREE_DB_HOST_PORT, ...).
kn_inventree_supports() {
  grep -q "^$2=" "$1/docker/defaults.env"
}

# kn_inventree_setting DIR KEY: the last value of KEY in the checkout's .env, empty when unset.
kn_inventree_setting() {
  local line
  line="$(grep -E "^(export )?$2=" "$1/.env" 2>/dev/null | tail -n 1 || true)"
  printf '%s\n' "${line#*=}"
}

# kn_inventree_owner DIR: "UID:GID" that the stack's containers run as and its data belongs to, as
# vl-itree 2.1+ computes it (scripts/lib/ownership.sh): ITREE_UID and ITREE_GID of .env, else the
# user who runs make. Empty for an earlier release, whose containers run as root. A command in the
# server runs as this owner, because vl-itree refuses data of another owner on the next start.
kn_inventree_owner() {
  local uid gid
  kn_inventree_supports "$1" ITREE_UID || return 0
  uid="$(kn_inventree_setting "$1" ITREE_UID)" && gid="$(kn_inventree_setting "$1" ITREE_GID)"
  printf '%s:%s\n' "${uid:-$(id -u)}" "${gid:-$(id -g)}"
}

# The instance's server container, named as vl-itree names it (scripts/lib/instance.sh).
kn_inventree_server() {
  local instance
  instance="$(kn_inventree_setting "$1" ITREE_INSTANCE)"
  printf '%s-server\n' "${instance:-$KN_INVENTREE_DEFAULT_PREFIX}"
}

# kn_inventree_stack_host INSTANCE: the host name of a named stack. It has a dot, as an instance
# profile asks for, and names under localhost resolve to this host without DNS.
kn_inventree_stack_host() {
  printf '%s.localhost\n' "${1#kn-}"
}

# kn_inventree_local_lines HTTPS HTTP DB INSTANCE: the .env settings of a local stack.
kn_inventree_local_lines() {
  local host="$KN_INVENTREE_DEV_HOST"
  [ -z "$4" ] || host="$(kn_inventree_stack_host "$4")"
  printf '%s\n' \
    "INVENTREE_BIND_ADDR=$KN_INVENTREE_LOCAL_BIND" \
    "INVENTREE_HTTP_PORT=$2" \
    "INVENTREE_HTTPS_PORT=$1" \
    "INVENTREE_SITE_URL=https://$host:$1" \
    "INVENTREE_TLS_MODE=internal"
  [ -z "$3" ] || printf 'INVENTREE_DB_HOST_PORT=%s\n' "$3"
  [ -z "$4" ] || printf 'ITREE_INSTANCE=%s\n' "$4"
}

# kn_inventree_replace_line FILE OLD NEW: replace the exact line OLD and keep the file's mode.
kn_inventree_replace_line() {
  local content line
  content="$(while IFS= read -r line || [ -n "$line" ]; do
    [ "$line" = "$2" ] && line="$3"
    printf '%s\n' "$line"
  done <"$1")" || return 1
  printf '%s\n' "$content" >"$1"
}

# kn_inventree_local_prepare DIR HTTPS HTTP DB INSTANCE: write a new .env with a random
# database password, or add missing settings to an existing one. A different value is refused.
kn_inventree_local_prepare() {
  local dir="$1" local_file="$1/.env" expected line key
  if [ ! -e "$local_file" ]; then
    (
      umask 077
      {
        echo "# Written by KN (docs/guide/inventree-instance.md) for a stack on this host."
        printf 'INVENTREE_DB_PASSWORD=%s\n' \
          "$(od -An -tx1 -N"$KN_INVENTREE_DB_PASSWORD_BYTES" /dev/urandom | tr -d ' \n')"
        kn_inventree_local_lines "$2" "$3" "$4" "$5"
      } >"$local_file"
    ) || return 1
    echo "Created $local_file (mode 600) with a random database password"
  else
    while IFS= read -r expected; do
      key="${expected%%=*}"
      line="$(grep -E "^(export )?$key=" "$local_file" | tail -n 1 || true)"
      if [ -z "$line" ]; then
        printf '%s\n' "$expected" >>"$local_file" || return 1
        echo "Added $expected to $local_file"
      elif [ -n "$5" ] &&
        [ "$line" = "INVENTREE_SITE_URL=https://$KN_INVENTREE_OLD_STACK_HOST:$2" ]; then
        # KN wrote this line for a named stack, so KN may also change it.
        kn_inventree_replace_line "$local_file" "$line" "$expected" || return 1
        echo "Changed $line to $expected in $local_file; start the stack again to use it"
      elif [ "${line#export }" != "$expected" ]; then
        echo "ERROR: $local_file must set $expected; change that line or the KN port variables" >&2
        return 1
      fi
    done < <(kn_inventree_local_lines "$2" "$3" "$4" "$5")
    echo "Kept $local_file; its settings match"
  fi
  # vl-itree creates its data directory with the right modes on the first start.
  (cd "$dir" && bash scripts/itree.sh check >/dev/null) || {
    echo "ERROR: bash scripts/itree.sh check failed in $dir; run make check there for details" >&2
    return 1
  }
}

# Django code run in the server container: a group with KN_RIGHTS (view, add, change) on the
# KN_ROLES and no other rights, a token-only user in that group only, staff only when KN_STAFF is
# 1 and never superuser, and a new token when KN_ISSUE is 1. The token is printed once, after the KN_TOKEN= marker. Saving the group runs InvenTree's
# update_group_roles, which turns the roles into Django permissions.
KN_INVENTREE_ACCOUNT_CODE='
import os
from django.contrib.auth.models import Group, User
from InvenTree.ready import cmd_context
from users.models import ApiToken, RuleSet, UserProfile
# manage.py shell is read-only for InvenTree, whose signals then skip profiles and group
# permissions. This session writes on purpose, as the web UI would.
cmd_context.update(read_only=False, shell=False)
group, _ = Group.objects.get_or_create(name=os.environ["KN_GROUP"])
wanted = set(os.environ["KN_ROLES"].split())
rights = set(os.environ["KN_RIGHTS"].split())
unknown = wanted - set(dict(RuleSet._meta.get_field("name").choices))
if unknown or rights - {"view", "add", "change"}:
    raise SystemExit("unknown InvenTree roles or rights: " + " ".join(sorted(unknown | rights)))
for name in wanted:
    RuleSet.objects.get_or_create(group=group, name=name)
for rule in RuleSet.objects.filter(group=group):
    on = rule.name in wanted
    flags = (on and "view" in rights, on and "add" in rights, on and "change" in rights, False)
    if (rule.can_view, rule.can_add, rule.can_change, rule.can_delete) != flags:
        rule.can_view, rule.can_add, rule.can_change, rule.can_delete = flags
        rule.save()
user, _ = User.objects.get_or_create(username=os.environ["KN_USER"])
UserProfile.objects.get_or_create(user=user)
user.is_staff = os.environ.get("KN_STAFF") == "1"
user.is_superuser = False
user.is_active = True
user.set_unusable_password()
user.save()
user.groups.set([group])
group.save()
if os.environ.get("KN_ISSUE") == "1":
    ApiToken.objects.filter(user=user, name=os.environ["KN_USER"], revoked=False).update(revoked=True)
    token = ApiToken(user=user, name=os.environ["KN_USER"])
    token.save()
    print("KN_TOKEN=" + token.token)
print("KN_ACCESS_OK")
'

# kn_inventree_token_current FILE: true when FILE holds a token the instance accepts. A token of
# an earlier volume, whose server secret is gone, gets 401 and is replaced by the caller.
kn_inventree_token_current() {
  local file="$1" header code
  [ -s "$file" ] || return 1
  header="$(umask 077 && mktemp)" || return 1
  printf 'Authorization: Token %s\n' "$(head -n 1 "$file")" >"$header"
  code="$(curl -sS -o /dev/null -w '%{http_code}' --max-time "$KN_INVENTREE_CURL_TIMEOUT_SECONDS" \
    --cacert "$(kn_inventree_ca_file)" -H @"$header" "$(kn_inventree_url)/api/user/me/" || true)"
  rm -f "$header"
  if [ "$code" = 401 ]; then
    echo "The token in $file is not valid for this instance (an earlier volume); issuing a new one"
    return 1
  fi
}

# kn_inventree_account DIR SERVER USER GROUP RIGHTS TOKEN_FILE [STAFF]: create or reset USER in
# GROUP with RIGHTS on the KN roles in the server container SERVER of the stack in DIR, as the
# stack's data owner, staff when STAFF is 1, and store a new token in TOKEN_FILE (mode 600) when
# the stored one is missing or not accepted.
kn_inventree_account() {
  local server="$2" user="$3" token_file="$6" issue=0 owner output token
  local -a as=()
  owner="$(kn_inventree_owner "$1")" || return 1
  [ -z "$owner" ] || as=(--user "$owner")
  kn_inventree_token_current "$token_file" || issue=1
  output="$(KN_GROUP="$4" KN_ROLES="$KN_INVENTREE_VIEW_ROLES" KN_RIGHTS="$5" KN_USER="$user" \
    KN_STAFF="${7:-0}" KN_ISSUE="$issue" docker exec "${as[@]}" -e KN_GROUP -e KN_ROLES \
    -e KN_RIGHTS -e KN_USER -e KN_STAFF -e KN_ISSUE "$server" sh -c 'cd "$INVENTREE_BACKEND_DIR/InvenTree" && exec python manage.py shell -c "$0"' \
    "$KN_INVENTREE_ACCOUNT_CODE" 2>/dev/null)" || {
    echo "ERROR: creating the $user account in $server failed; check: docker logs $server" >&2
    return 1
  }
  if ! printf '%s\n' "$output" | grep -qx 'KN_ACCESS_OK'; then
    echo "ERROR: $server did not confirm the $user account" >&2
    return 1
  fi
  if [ "$issue" = 0 ]; then
    echo "Kept the $user token in $token_file; delete the file to issue a new one"
    return 0
  fi
  token="$(printf '%s\n' "$output" | sed -n 's/^KN_TOKEN=//p' | tail -n 1)"
  if [ -z "$token" ]; then
    echo "ERROR: $server did not return a token" >&2
    return 1
  fi
  (umask 077 && mkdir -p "$(dirname "$token_file")" && printf '%s\n' "$token" >"$token_file") ||
    return 1
  echo "Stored a new $user token in $token_file (mode 600)"
}

# kn_inventree_local_access DIR: export the internal CA, verify the API and the web UI with it
# (vl-itree 2.1+), create the view-only account, issue a token when the stored one is missing or
# not accepted, then check. Paths come from the KN_INVENTREE_* variables.
kn_inventree_local_access() {
  local dir="$1" ca_file
  ca_file="$(kn_inventree_ca_file)"
  (umask 077 && mkdir -p "$(dirname "$ca_file")") || return 1
  (cd "$dir" && bash scripts/itree.sh export-ca "$ca_file" >/dev/null) || {
    echo "ERROR: could not export the CA root; is the stack up? (make -C $dir up)" >&2
    return 1
  }
  if [ -f "$dir/$KN_INVENTREE_VERIFY_FILE" ]; then
    (cd "$dir" && bash scripts/itree.sh verify "$ca_file") || {
      echo "ERROR: the stack in $dir failed vl-itree's verify; see the lines above" >&2
      return 1
    }
  fi
  kn_inventree_account "$dir" "$(kn_inventree_server "$dir")" "$KN_INVENTREE_USER" \
    "$KN_INVENTREE_GROUP" view "$(kn_inventree_token_file)" || return 1
  kn_inventree_check
}
