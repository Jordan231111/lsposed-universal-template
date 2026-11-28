# Implementing target adapters

The template supplies process scope, early Java integration, settings, library observation,
IL2CPP metadata, feature dependencies and installation lifecycle. Target adapters supply the
verified semantics, calling convention, readiness evidence and ownership rules for their host.

## Integration points

Register controls in `ModuleFeatures.register()`. Saved values load after registration.
`onPackageLoaded(module, param)` receives the target classloader before Application attachment
and content-provider initialization. Package callbacks can repeat, so retain successful hook
handles and make installation idempotent. `onApplicationReady(app)` receives the application
context and loaded settings.

Define native groups in `module_features.cpp`. Start library observers in
`module_features::start(package, data_dir)`. Bootstrap sends saved settings before starting
the feature runtime. Later registry changes deliver coherent JNI snapshots. One native worker
coalesces changes and invokes adapters serially. The empty template starts no feature worker.

A group declares its ID, optional toggle key, dependencies, master policy and apply/remove
callbacks. Callbacks return ready, waiting with a reason, or failed with a reason.
Group count is dynamic. Missing dependencies, duplicate IDs and cycles fail before callbacks run.
Independent groups can remain usable when another group is unsupported.

An apply callback validates its complete binding set before installation, retains each installed
handle immediately and updates existing installations idempotently. Removal runs after partial
installation failure and in reverse dependency order. Failed removal retains the group and its
prerequisite resources for a later retry. Its gate stays closed. Adapters retain failed unhook
handles and propagate write/protection-restoration errors.

Resolve `runtime().gate("group_id")` once and retain the gate in the proxy. Check `gate.active()`
before applying effects. Reads use precomputed dependency masks and atomics, with no allocation,
lock, JNI, string lookup or scan. Publish numeric settings through adapter-owned atomics or
immutable snapshots. In-flight callbacks also need safe access to the data they already acquired.

An update invalidates the previous settings publication immediately. A superseded worker batch
cannot reactivate it. Gates open after the complete current batch finishes. Status reports each
group's requested state, result and detail.

The native startup switch controls loading independently of the gameplay master. A group with
`follows_master=false` can retain its own privacy policy while gameplay is disabled. Give it
an explicit toggle. Gameplay can declare required coverage groups as dependencies.

## Readiness and ownership

Call `runtime().refresh()` after validated library, assembly or owner-thread readiness events.
Waiting groups retry on these events and settings changes. The feature worker has no polling
timer or fixed startup deadline. The optional IL2CPP observer forwards readiness and retirement
to the default runtime.

IL2CPP readiness callbacks run on its observer worker. Retirement callbacks can execute under
the loader lock and must only invalidate or signal. `retire()` closes gates, prevents future
adapter calls and requires a fresh runtime for another lifetime. Independent engines can own
separate `features::Runtime` instances.

Unity scene APIs, Cocos nodes, Lua stacks and UI callbacks require their validated owner thread.
An adapter can post setup there, return waiting and signal refresh when setup completes.
Avoid waiting synchronously for the feature worker from an engine callback.

Before image unload, quiesce in-flight callbacks, finish or cancel owned work and remove hooks
while their runtime is alive. A directly owned `features::Plan` exposes serialized `stop()`.
Retirement provides invalidation when teardown is no longer safe. Runtime destruction invalidates
and joins its worker. An adapter blocked indefinitely inside an engine call still needs cancellation.

## Executable example

The [owned native fixture](../tests/device/feature_adapter.cpp) observes a host library, resolves
its exported C function, installs a ShadowHook shared proxy, consumes the multiplier setting and
uses a dependency gate. Disabling the prerequisite restores the original function. The builder
inserts this adapter into a freshly configured module and tests release JNI and embedded LSPatch.
Replace the owned fixture contract with a validated target resolver and proxy prototype.
[Build and run the fixture](../tests/README.md)

## Reference modules

| Reference | Actual integration | Reusable requirement |
| --- | --- | --- |
| Another Eden | Cocos/native C++ with Lua and GL-thread jobs | Ownership, Lua lifetime, cancellation, save acknowledgements and prevention of replay |
| Candy Crush | Custom native engine with RTTI/call-flow/unwind resolution | Semantic uniqueness, prerequisite coverage, overlap checks and instruction rollback |
| ReLevel | Exported IL2CPP metadata and complete method/field contracts | Typed values, retained method context and grouped installation |
| Neural Cloud migration | IL2CPP plus hot-update interpreter frames | Late assemblies, exact method filtering and reviewed interpreter ABI adapters |

The local production sources were reviewed at the linked commits. Neural Cloud's newer migration
branch was compared with its older main branch. Another Eden's maintained local module is the
`ae-pcd-stamp-tracer` checkout.
[Another Eden](https://github.com/Jordan231111/ae-pcd-stamp-tracer/tree/ee10bee94def0571d465301453c10e98f02dca7d),
[Candy Crush](https://github.com/Jordan231111/candymodule/tree/753dd5986a32cc23bb8d11c1a631c7c2f98a2381),
[ReLevel](https://github.com/Jordan231111/ReLevel/tree/bb1e48d2c3cdea68b233349c2631f5c95cf18fd6),
[Neural Cloud](https://github.com/Jordan231111/neuralcloudmodule/tree/4f055b41aaa5612a0710a2734fc9167d851ffb21)

## Target-specific capabilities

- Native instruction edits need expected-current-byte and overlap checks, permission restoration,
  instruction-cache maintenance and rollback. Gates govern cooperating proxies. Candy-style direct
  instruction patches still require their own concurrency protocol.
- IL2CPP selection includes assembly, class, full signature and dispatch semantics. Shared generic
  code, value-type native ABI and interpreter frames require explicit adapters. `read_enum<T>`
  checks the underlying integral type through optional enum exports. Primitive/reference access
  remains usable when those exports are absent.
- Mono adapters own domain attachment, roots and reload invalidation. Lua adapters select the
  exact Lua/LuaJIT ABI, preserve the stack, use protected calls and invalidate references on close.
  Cocos/custom engines own scene references and callback captures.
- Commands need request IDs, owner-thread scheduling, bounded work, cancellation and completion
  records. Settings reconciliation can repeat. Inventory changes, purchases, saves and grants
  therefore belong in a separate command workflow with explicit prevention of replay.
- Async work needs engine/account/scene generations. A failed response after mutation requires
  reconciliation with actual host state. Activity recreation cannot imply command replay.
- Required protection coverage enumerates native, Java, interpreter and transport paths.
  Report resolution, installation and exercised behavior separately. Preserve authentication,
  save and protocol contracts required by the controlled environment.
- Classloaders, process scope, ABI, split APKs and late-loaded code are explicit inputs.
  Multiple writers need coordinated persistence or separate files. The baseline controls cover
  booleans and bounded floats. Exact 64-bit quantities, lists and actions need typed controls.

Exact semantic resolvers, Mono/Lua adapters, interpreter frame adapters, transactional command
queues and target-specific protection implementations remain consuming-module work. Existing
raw memory and metadata interfaces remain available alongside the lifecycle APIs.

Complete enforcement isolation also involves backend configuration and test-account policy.
Injected code shares the host process's visibility and privileges. Local reporting controls
cannot establish secrecy from the host or coverage of server-side decisions.

## Protection coverage in the references

Candy's adapter resolves distinct core and event validation/reporting paths and treats required
coverage as a prerequisite for gameplay. ReLevel combines signature-checked security/report hooks
with a scoped native/Java resolver policy. Another Eden uses specific SDK reporting fields and a
validated native traced-process path. Its opaque Pangle JNI reporting path remains unresolved.
Neural Cloud's newer adapter covers identified analytics/crash/event facades, early consent and
selected diagnostic transport batches. Its source preserves callback and batch-completion
contracts. These implementations cover different mechanisms and require different evidence.

Represent each required mechanism as a named group. Its apply callback should reject a partial
required binding set, retain successful handles for cleanup, and report the missing contract.
The gameplay group's dependencies can span several such groups. Record observed calls and
test the meaningful protocol outcomes in the controlled environment. Installation counts alone
cannot establish that every reporting route, integrity monitor or interpreter path was exercised.
Existing sockets, alternate resolvers, native SDK entry points and newly loaded code need their
own coverage decisions. Backend-side enforcement requires the developer-controlled test policy.
