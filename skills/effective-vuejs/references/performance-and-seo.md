# Chapter 10 (Part 1): Performance & SEO (Items 63-65)

## Item 63: Measure before optimizing
Measure with PageSpeed Insights / WebPageTest (production), DevTools Performance / `app.config.performance` / Vue DevTools (local), and `npx nuxi analyze` / Nuxt DevTools (Nuxt). Never optimize on guesswork alone.
| Symptom | Mitigation |
|---|---|
| Slow initial render | SSR / SSG (Item 51), lazy-loaded routes, `defineAsyncComponent` / `Lazy`, audit heavy dependencies (e.g., `lodash` -> `lodash-es`) |
| Entire list re-renders on partial change | Stabilize props passed to children (`:active="item.id === activeId"`), stabilize `computed` (Item 11) |
| Lists with thousands of rows | Virtual scrolling (e.g., `vue-virtual-scroller`) |
| Tracking overhead on massive data | `shallowRef` (Item 10) |
| Static subtrees | `v-once`; for conditional update skipping, `v-memo` (not available in Vapor Mode) |
| Heavy hydration | Delayed hydration, fewer plugins (Items 52, 53) |

## Item 64: Use Nuxt's built-in components
- `<NuxtLink>` (prefetches when visible; `prefetchOn: { interaction: true }` is also available).
- `<NuxtImg>` (`@nuxt/image` 2.x): add `:preload="{ fetchPriority: 'high' }"` and `loading="eager"` on LCP images, `loading="lazy"` on others. Always specify `width` and `height` to prevent CLS.
- `@nuxt/fonts` (self-hosting and fallback font metrics), `@nuxt/scripts` (defer third-party scripts with `trigger`).
- Nuxt 4.6: `experimental.early404`, `serialize: false` (Item 45).

## Item 65: Manage SEO with `useSeoMeta` and `useHead`
```vue
<script setup lang="ts">
const { data: post } = await useFetch(`/api/posts/${route.params.slug}`)
useSeoMeta({
  title: () => post.value?.title,                 // Pass dynamic values as getters
  description: () => post.value?.summary,
  ogImage: () => post.value?.image,
})
</script>
```
- Use typed `useSeoMeta` for SEO tags and `useHead` for other head elements. Put static defaults (`lang`, favicon, default `title`) in `app.head`. Define `titleTemplate` functions in `app.vue`.
- `definePageMeta` is extracted at build time and cannot contain dynamic values. Use `useHeadSafe` if user input must be placed in `<head>`.
- Sources: https://vuejs.org/guide/best-practices/performance.html , https://nuxt.com/docs/4.x/guide/best-practices/performance , https://nuxt.com/docs/4.x/getting-started/seo-meta , https://nuxt.com/blog/v4-6
