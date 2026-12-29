# Chapter 3: Components (Items 15-24)

## Table of Contents
- Item 15: Use `<script setup lang="ts">` and type-based `defineProps`
- Item 16: Destructure props with defaults and pass getters to `watch`
- Item 17: Never mutate props (one-way data flow)
- Item 18: Use `defineModel` for `v-model` and watch for default mismatches
- Item 19: Type `emits` with named tuples
- Item 20: Type `provide`/`inject` with `InjectionKey`
- Item 21: Use `useTemplateRef` for template refs and `useId` for IDs
- Item 22: Declare type parameters with the `generic` attribute
- Item 23: Follow essential Style Guide rules
- Item 24: Avoid unnecessary component abstraction

## Item 15: Use `<script setup lang="ts">` and type-based `defineProps`
Write new SFCs using Composition API `<script setup lang="ts">`. Do not author new Options API components. Do not rewrite existing Options API code unless asked; only propose migration.
```vue
<script setup lang="ts">
import type { User } from '~/types'          // Imported types are supported
interface Props { user: User; compact?: boolean }
const { user, compact = false } = defineProps<Props>()
</script>
```

## Item 16: Destructure props with defaults and pass getters to `watch`
- From Vue 3.5+, destructured props remain reactive—the compiler rewrites accesses to `props.x`. In Vue <= 3.4 they become constants, so check the version first (Item 1).
- Wrap destructured props in a getter when passing them to `watch` or composables: `watch(() => id, ...)`, `useItem(() => id)`.
- Mutable defaults (arrays, objects) can be written directly as `= []` when destructuring. When using `withDefaults`, wrap them in a factory function.

## Item 17: Never mutate props (one-way data flow)
```ts
props.count++                                 // Don't: props are read-only
const local = ref(props.initialCount)         // Do: use as initial value (does not track subsequent updates)
const normalized = computed(() => props.size.trim().toLowerCase())   // Do: derive a transformed value
```
Do not mutate nested properties of object or array props either—it obscures parent state ownership. Emit an event so the parent performs the update.

## Item 18: Use `defineModel` for `v-model` and watch for default mismatches
```vue
<script setup lang="ts">
const model = defineModel<string>({ required: true })
const [title, titleModifiers] = defineModel<string, 'trim'>('title', {
  set: (v) => (titleModifiers.trim ? v.trim() : v),
})
</script>
<template><input v-model="model" /></template>
```
- If you use `defineModel({ default: 1 })` and the parent omits the prop, the parent sees `undefined` while the child sees `1`, causing desynchronization. Either ensure the parent always passes a value or use `required: true`.

## Item 19: Type `emits` with named tuples
```ts
const emit = defineEmits<{ select: [id: string]; close: [] }>()
emit('select', item.id)
```
Type event handler arguments explicitly (e.g., `(e: Event) => (e.target as HTMLInputElement).value`).

## Item 20: Type `provide`/`inject` with `InjectionKey`
```ts
// keys.ts
export const ThemeKey: InjectionKey<Ref<'light' | 'dark'>> = Symbol('theme')
// provider
provide(ThemeKey, theme)
// consumer
const theme = inject(ThemeKey)                 // Type is Ref<...> | undefined
if (!theme) throw new Error('ThemeKey is not provided')
```
When injecting with a string key, pass both a type argument and a default (`inject<string>('foo', 'bar')`). Consider `provide`/`inject` when prop drilling exceeds 3 levels (Item 30).

## Item 21: Use `useTemplateRef` for template refs and `useId` for IDs
```ts
const input = useTemplateRef<HTMLInputElement>('input')   // Vue 3.5+: inferred automatically for static refs
onMounted(() => input.value?.focus())                        // null before mount or when hidden by v-if
const id = useId()                                           // Stable ID matching between SSR and client
```
```vue
<label :for="id">Name</label><input :id="id" ref="input" />
```
Type child component refs with `InstanceType<typeof Child>`, or `ComponentExposed<typeof Comp>` from `vue-component-type-helpers` for generic components. Keep what children expose via `defineExpose` minimal.

## Item 22: Declare type parameters with the `generic` attribute
```vue
<script setup lang="ts" generic="T extends { id: string }">
const { items } = defineProps<{ items: T[] }>()
const emit = defineEmits<{ pick: [item: T] }>()
</script>
```

## Item 23: Follow essential Style Guide rules
| Rule | Don't | Do |
|---|---|---|
| Multi-word component names | `Todo.vue` | `TodoItem.vue` |
| Stable `:key` on `v-for` | `v-for="x in xs"`, `:key="index"` (when reorderable) | `:key="x.id"` |
| Never combine `v-if` and `v-for` on the same element | `<li v-for="u in users" v-if="u.active">` | Filter via `computed`, or put `v-if` inside `<template v-for>` |
| Define props with detail | `defineProps(['user'])` | Type-based declarations |
| Keep template expressions simple | Long ternaries or method chains | Extract to `computed` |
| Scope component styles | Global `<style>` | `<style scoped>` or CSS Modules |

Respect existing project naming conventions (such as `Base` prefixes or parent-prefixed child names) first.
- Source: https://vuejs.org/style-guide/

## Item 24: Avoid unnecessary component abstraction
Component instances are significantly heavier than plain DOM nodes. Avoid wrapping every row of a large list in renderless components or HOCs. When reusing logic alone, use a composable instead of a component (Item 25).
- Sources: https://vuejs.org/guide/components/props.html , https://vuejs.org/guide/components/v-model.html , https://vuejs.org/guide/typescript/composition-api.html , https://vuejs.org/guide/best-practices/performance.html
