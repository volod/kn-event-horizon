# shellcheck shell=bash
# Grant the approved write roles on a local write-approved InvenTree instance.
# Source common.sh, inventree.sh and inventree-local.sh, and run kn_load_env first.
# Guide: docs/guide/inventree-instance.md.

# Django code run in the server container: view on KN_VIEW_ROLES, add and change on
# KN_WRITE_ROLES, no delete, staff only when KN_STAFF is 1, never superuser. An existing
# password stays. A new token is printed once after the KN_TOKEN= marker.
KN_INVENTREE_GRANT_CODE='
import os
from django.contrib.auth.models import Group, User
from InvenTree.ready import cmd_context
from users.models import ApiToken, RuleSet, UserProfile
cmd_context.update(read_only=False, shell=False)
group, _ = Group.objects.get_or_create(name=os.environ["KN_GROUP"])
view = set(os.environ["KN_VIEW_ROLES"].split())
write = set(os.environ["KN_WRITE_ROLES"].split())
wanted = view | write
unknown = wanted - set(dict(RuleSet._meta.get_field("name").choices))
if unknown or not write:
    raise SystemExit("unknown InvenTree roles: " + " ".join(sorted(unknown)))
for name in wanted:
    RuleSet.objects.get_or_create(group=group, name=name)
for rule in RuleSet.objects.filter(group=group):
    on_write = rule.name in write
    flags = (rule.name in view or on_write, on_write, on_write, False)
    if (rule.can_view, rule.can_add, rule.can_change, rule.can_delete) != flags:
        rule.can_view, rule.can_add, rule.can_change, rule.can_delete = flags
        rule.save()
user, created = User.objects.get_or_create(username=os.environ["KN_USER"])
UserProfile.objects.get_or_create(user=user)
user.is_staff = os.environ.get("KN_STAFF") == "1"
user.is_superuser = False
user.is_active = True
if created:
    user.set_unusable_password()
user.save()
user.groups.set([group])
group.save()
ApiToken.objects.filter(user=user, name=os.environ["KN_USER"], revoked=False).update(revoked=True)
token = ApiToken(user=user, name=os.environ["KN_USER"])
token.save()
print("KN_TOKEN=" + token.token)
print("KN_ACCESS_OK")
'

# kn_inventree_url_host_port: print "HOST PORT" of KN_INVENTREE_URL.
kn_inventree_url_host_port() {
  local rest hostport
  rest="${1#https://}"
  hostport="${rest%%/*}"
  printf '%s %s\n' "${hostport%%:*}" "${hostport##*:}"
}

# kn_inventree_local_server URL: the running server whose proxy publishes the URL port.
kn_inventree_local_server() {
  local host port name ports proxy="" server found=0
  read -r host port < <(kn_inventree_url_host_port "$1")
  case "$host" in
    *.localhost | localhost | 127.0.0.1) ;;
    *)
      echo "ERROR: a write grant runs only on a local instance, not $host" >&2
      return 1
      ;;
  esac
  [ "$port" != "$host" ] || {
    echo "ERROR: KN_INVENTREE_URL must name the HTTPS port" >&2
    return 1
  }
  while IFS=$'\t' read -r name ports; do
    [[ "$ports" == *":${port}->"* ]] || continue
    found=$((found + 1))
    proxy="$name"
  done < <(docker ps --format $'{{.Names}}\t{{.Ports}}')
  if [ "$found" -ne 1 ] || [[ "$proxy" != *-proxy ]]; then
    echo "ERROR: no single local proxy publishes port $port; is the instance up?" >&2
    return 1
  fi
  server="${proxy%-proxy}-server"
  if [ "$(docker inspect --format '{{.State.Running}}' "$server" 2>/dev/null)" != true ]; then
    echo "ERROR: $server is not running" >&2
    return 1
  fi
  printf '%s\n' "$server"
}

# kn_inventree_write_access [INSTANCE]: grant the write-approved roles on the local instance,
# store a new kn-exchange token, and check the result.
kn_inventree_write_access() {
  local url instance actual policy view write staff server user output token token_file
  local -a as=()
  url="$(kn_inventree_url)"
  instance="${1:-}"
  if [ -z "$instance" ]; then
    instance="$(kn_inventree_access --url "$url" match)" || return 1
  fi
  case "$instance" in
    kn-inventree-*)
      echo "ERROR: KN stacks stay view-only; grant writes only on a write-approved instance" >&2
      return 1
      ;;
  esac
  actual="$(kn_inventree_fingerprint "$(kn_inventree_ca_file)")" || return 1
  kn_inventree_access --url "$url" --instance "$instance" --ca-sha256 "$actual" profile || return 1
  policy="$(kn_inventree_access --url "$url" --instance "$instance" --ca-sha256 "$actual" policy)" ||
    return 1
  view="$(printf '%s\n' "$policy" | sed -n 's/^view_roles=//p')"
  write="$(printf '%s\n' "$policy" | sed -n 's/^write_roles=//p')"
  staff="$(printf '%s\n' "$policy" | sed -n 's/^staff=//p')"
  server="$(kn_inventree_local_server "$url")" || return 1
  user="$(docker inspect --format '{{.Config.User}}' "$server" 2>/dev/null || true)"
  [ -z "$user" ] || as=(--user "$user")
  output="$(KN_GROUP="$KN_INVENTREE_GROUP" KN_VIEW_ROLES="$view" KN_WRITE_ROLES="$write" \
    KN_USER="$KN_INVENTREE_USER" KN_STAFF="$staff" docker exec "${as[@]}" \
    -e KN_GROUP -e KN_VIEW_ROLES -e KN_WRITE_ROLES -e KN_USER -e KN_STAFF "$server" \
    sh -c 'cd "$INVENTREE_BACKEND_DIR/InvenTree" && exec python manage.py shell -c "$0"' \
    "$KN_INVENTREE_GRANT_CODE" 2>/dev/null)" || {
    echo "ERROR: granting write roles in $server failed; check: docker logs $server" >&2
    return 1
  }
  if ! printf '%s\n' "$output" | grep -qx 'KN_ACCESS_OK'; then
    echo "ERROR: $server did not confirm the write grant" >&2
    return 1
  fi
  token="$(printf '%s\n' "$output" | sed -n 's/^KN_TOKEN=//p' | tail -n 1)"
  if [ -z "$token" ]; then
    echo "ERROR: $server did not return a token" >&2
    return 1
  fi
  token_file="$(kn_inventree_token_file)"
  (
    umask 077 && mkdir -p "$(dirname "$token_file")" && printf '%s\n' "$token" >"$token_file" &&
      chmod 600 "$token_file"
  ) || return 1
  echo "Stored a new $KN_INVENTREE_USER token in $token_file (mode 600)"
  kn_inventree_check "$instance"
}
