# InvenTree instance access

## Work contract

```markdown
#### provide-inventree-instance-access

Reading the owner's InvenTree instance needs access the owner grants and data boundaries the owner
sets.

- Serves: `inventree-exchange` -- [InvenTree exchange](../design/spec.md#inventree-exchange)
- Lane: HUMAN
- Agent status: BLOCKED BY HUMAN
- Dependencies: This task is for the production instance, a separate vl-itree node with its own
  endpoint. The development instance on the KN host is already set up by
  `make inventree-dev-prepare` and `make inventree-dev-access`
  ([InvenTree instance setup](../guide/inventree-instance.md)). The owner provides the instance's
  HTTPS site URL and, when the proxy uses its internal CA, the exported root certificate and its
  SHA-256 fingerprint for the instance profile.
  The owner also provides a dedicated `kn-exchange` InvenTree user with view-only roles
  `part_category`, `part`, and `purchase_order`, its token in the local environment, and the list
  of allowed resources. An agent prepares the access checklist and the instance profile template
  from the [vl-itree deployment
  facts](../design/integrations/inventree.md#the-vl-itree-deployment) and the `vl-itree` API user
  guide.
- User-visible outcome: A non-secret instance profile draft and a recorded access decision.
- Scope boundary: Access and facts only. Credentials stay out of Git. Write access is a separate
  decision in `approve-inventree-write-exchange`.
- Data and artifact paths: `interchange/inventree/instances/vl-itree.yaml`, and the task record.
- Execution path: The owner supplies access. The agent sets `KN_INVENTREE_URL`,
  `KN_INVENTREE_CA_FILE`, `KN_INVENTREE_CA_SHA256`, and `KN_INVENTREE_TOKEN_FILE`, records the
  non-secret profile, and checks the token with `make inventree-check`.
- Acceptance gates: The instance answers with its software and API versions using the provided
  token, and the profile records the allowed resources.
- Documentation target: `current/inventree-exchange.md` listed in the
  [areas index](current.md#areas).
```

The request also asked to rebuild what is missing after a change of development host.

Scope change by the owner on 2026-12-17: "change spec and use local instance of vl-itree", served
over HTTPS with a CA generated locally and trusted on the host. The instance is therefore the
checkout on the KN host, not a separate production node.

## Implementation and decisions

- **Access decision.** KN may read the local `vl-itree` instance. The owner was asked which
  resources and whether stock is included, with no stock as the stated default, and answered with
  the instance only. The profile therefore uses the ten resources of the design's mapping and
  excludes stock. The owner can narrow the list in the profile. Writing is not approved.
- **Local HTTPS.** The site URL changed from `https://localhost:18443` to
  `https://inventree.localhost:18443`: a profile needs a host name with a dot, and names under
  `localhost` resolve to the host without DNS. The proxy's internal CA, generated on the first
  start, issues and renews the certificate. Its root was added to the system trust store as
  `/usr/local/share/ca-certificates/vl-itree-root-ca.crt`. The test and candidate stacks keep
  `localhost` and their own CAs, which are not trusted system-wide.
- **Profile.** `interchange/inventree/instances/vl-itree.yaml` records the URL and the resources.
  It stays a `candidate`. Every development host generates its own CA, so the fingerprint is not
  in this tracked file; `KN_INVENTREE_CA_SHA256` pins it per host.
- **Access rules.** `kn.interchange.inventree.access` replaces the inline Python of
  `kn_inventree_check`. It now refuses view roles beyond the three, as the vl-itree API user guide
  asks ("no other entry"). Before, a token that could also view sales orders passed.
- **Profile check.** `make inventree-check INSTANCE=<id>` validates the profile and compares its
  endpoint and CA fingerprint with the variables before the token is sent. The resource list
  decides whether the stock roles are required or refused.
- **Template and checklist.** `docs/guide/templates/inventree-instance.yaml` validates as a
  candidate. The guide lists what the owner of a separate node provides, and which item is secret.
- **Profile schema.** The allowlist gains `supplier_price_break`: the supply coverage excludes the
  nested copy in favour of that resource, but no profile could allow it. The adapter block gains
  the optional `ca_sha256`, which this task's dependencies ask the profile to hold.
- **Test isolation defect.** The InvenTree shell tests called `kn_load_env`, and the checkout's
  `.env` wins over the environment. On this host `.env` sets `DATA_DIR`, so the tests wrote fake
  CA, token, and release files into the real `$DATA_DIR/secrets/inventree/`,
  `$DATA_DIR/inventree-test/`, and `$DATA_DIR/inventree-candidate/`. All of these were created on
  the same day; they were removed and rebuilt. The KN database was not affected. With this task's
  `KN_INVENTREE_*` lines in `.env`, the same tests would have read the owner's settings. The test
  helper no longer calls `kn_load_env`, and a regression test covers it.
- **Specification.** The target release paragraph still named `vl-itree` `v1.0.0`; it is `v2.0.0`.

Finding: on 1.7.6 the three view roles also let the token read contacts,
addresses, users, purchase orders, and the audit log. Only the allowlist keeps KN away from them.

## Acceptance evidence

Status: accepted on 2026-12-17.

| Check | Result |
| --- | --- |
| Development stack rebuilt: `make inventree-dev-prepare`, vl-itree `make up`, `make inventree-dev-access` | `InvenTree 1.7.6 (API 570) at https://localhost:18443`, view-only `part, part_category, purchase_order`; ports on `127.0.0.1` only. The checkout is at `d94ec75`, two commits after `v2.0.0`, with the same image pins |
| Test stack rebuilt: `make inventree-test-prepare`, `make test-inventree` from an empty volume | Release `v2.0.0` (`5cbbd3f`); seed counts as expected; `4 passed`; containers removed after the run |
| Rehearsal of a separate node: `v2.0.0` as a throwaway instance at `https://inventree.localhost:48443`, with the owner steps of the guide and a token issued once over basic authentication | `kn source validate` gave `valid`, `candidate`; `make inventree-check INSTANCE=rehearsal` passed. The group and user were created with Django code, not through the web UI. The instance and its data were removed |
| Refusals on the rehearsal node | Another CA fingerprint and another URL stopped before a request; a profile with `stock` failed with the two missing roles |
| Reads with the rehearsal token | 200 for all ten resources of the template; 403 for stock, stock locations, sales orders, and builds; 200 for contacts, addresses, users, purchase orders, and audit |
| `make ci`, after `make bootstrap` added the locked `pytest-xdist` that this host lacked | `2186 passed`; format, lint, typing, complexity, shell lint, links, plan, and research checks clean. With the stacks up, `make test-inventree` passed again |
| The instance answers with the provided token | `make inventree-check INSTANCE=vl-itree`: `InvenTree 1.7.6 (API 570) at https://inventree.localhost:18443, user kn-exchange`, view-only `part, part_category, purchase_order` |
| The profile records the allowed resources | `kn source validate` gives `valid`, `candidate`; the check prints the ten allowed resources |
| Trusted HTTPS | Before the root was installed, `curl` without a CA file refused the connection. After, `curl` and Python with the system store get 200, and OpenSSL gives `Verify return code: 0` for `inventree.localhost`. HTTP on 18080 answers 308 to the HTTPS URL. All ports are on `127.0.0.1` |

CA fingerprint:
`1E:4B:79:D9:F2:DD:8E:D8:B4:29:DF:4C:55:66:B7:9C:9F:96:23:99:2C:64:78:CA:4B:CD:0F:17:0D:D0:89:EF`.

Checked for `align-vl-itree-release`: the five running containers use the four pinned images, and the
launcher refuses `inventree`, an empty password, and a short one.

## Handoff

- Plan before: 143 tasks (119 agent, 24 human). After: 142 tasks (119 agent, 23 human). The task
  was removed from the `Requires` of `vl-itree-read-acceptance` and from eight `Human prerequisites`
  lists.
- `align-vl-itree-release` followed on the same day
  ([record 0102](0102-inventree-exchange-align-vl-itree-release.md)).
- `inventree-read-import` replaces the profile's parser, fingerprint, and mapping placeholders and
  defines how the adapter reads the token file that `auth_env` names.
- A new data volume has a new CA, and the trusted root then changes
  ([guide](../../guide/inventree-instance.md#trust-the-ca-on-this-host)).
- The instance is left running and holds no data. The test stack is stopped and keeps its data.
