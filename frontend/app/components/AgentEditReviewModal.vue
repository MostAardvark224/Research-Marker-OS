<template>
  <Transition name="modal-fade">
    <div
      v-if="batch"
      class="fixed inset-0 z-[120] flex items-center justify-center p-4 bg-slate-950/60 backdrop-blur-sm"
      @click.self="!busy && $emit('dismiss')"
    >
      <div
        class="flex max-h-[85vh] w-full max-w-lg transform flex-col overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/95 text-left shadow-2xl transition-all"
      >
        <!-- Header -->
        <div class="flex items-start gap-3 border-b border-slate-800 px-6 py-4">
          <div
            class="rounded-full bg-amber-500/10 p-2.5 ring-1 ring-amber-500/20 flex-shrink-0"
          >
            <Icon
              name="material-symbols:robot-2-outline"
              class="text-2xl text-amber-400"
            />
          </div>
          <div class="min-w-0 flex-1">
            <h3 class="text-base font-semibold leading-6 text-slate-100">
              Agent wants to update your library
            </h3>
            <p class="mt-1 text-xs text-slate-400">
              {{ summaryLine }}
            </p>
            <p v-if="pendingCount > 1" class="mt-1 text-[11px] text-slate-500">
              Batch {{ currentIndex + 1 }} of {{ pendingCount }} awaiting review
            </p>
          </div>
        </div>

        <!-- Agent-provided summary -->
        <div
          v-if="batch.summary"
          class="border-b border-slate-800 bg-white/[0.02] px-6 py-3"
        >
          <p class="text-xs italic text-slate-400 break-words">
            "{{ batch.summary }}"
          </p>
        </div>

        <!-- Items -->
        <div class="min-h-0 flex-1 overflow-y-auto px-6 py-4 space-y-4">
          <div v-if="folderItems.length">
            <p
              class="mb-2 text-[11px] font-bold uppercase tracking-widest text-slate-500"
            >
              New folders ({{ folderItems.length }})
            </p>
            <ul class="space-y-1.5">
              <li
                v-for="item in folderItems"
                :key="item.id"
                class="flex items-center gap-2 rounded-lg border border-white/5 bg-white/[0.02] px-3 py-2"
              >
                <Icon
                  name="material-symbols:create-new-folder-outline"
                  class="flex-shrink-0 text-lg text-indigo-300"
                />
                <span class="truncate font-mono text-xs text-slate-200">
                  {{ item.payload.path }}
                </span>
              </li>
            </ul>
          </div>

          <div v-if="paperItems.length">
            <p
              class="mb-2 text-[11px] font-bold uppercase tracking-widest text-slate-500"
            >
              New papers ({{ paperItems.length }})
            </p>
            <ul class="space-y-1.5">
              <li
                v-for="item in paperItems"
                :key="item.id"
                class="rounded-lg border border-white/5 bg-white/[0.02] px-3 py-2"
              >
                <div class="flex items-center gap-2">
                  <Icon
                    name="material-symbols:picture-as-pdf-outline"
                    class="flex-shrink-0 text-lg text-rose-300"
                  />
                  <span class="truncate text-xs font-medium text-slate-200">
                    {{ paperTitle(item) }}
                  </span>
                  <span
                    class="ml-auto flex-shrink-0 rounded px-1.5 py-0.5 text-[10px] font-medium"
                    :class="sourceBadge(item).class"
                  >
                    {{ sourceBadge(item).label }}
                  </span>
                </div>
                <div
                  class="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 pl-7 text-[11px] text-slate-500"
                >
                  <span class="inline-flex items-center gap-1">
                    <Icon name="material-symbols:folder-outline" />
                    {{ item.payload.folder_path || "Top level" }}
                  </span>
                  <span
                    v-if="item.payload.url"
                    class="truncate font-mono [overflow-wrap:anywhere]"
                  >
                    {{ item.payload.url }}
                  </span>
                  <span
                    v-else-if="item.payload.local_path"
                    class="truncate font-mono [overflow-wrap:anywhere]"
                  >
                    {{ item.payload.local_path }}
                  </span>
                </div>
              </li>
            </ul>
          </div>
        </div>

        <!-- Error from a prior failed apply (if any) -->
        <div
          v-if="errorMessage"
          class="border-t border-red-500/20 bg-red-500/5 px-6 py-3"
        >
          <p class="text-[11px] text-red-300 break-words">{{ errorMessage }}</p>
        </div>

        <!-- Footer -->
        <div class="flex gap-3 border-t border-slate-800 px-6 py-4">
          <button
            type="button"
            :disabled="busy"
            class="flex-1 rounded-lg border border-slate-700 bg-slate-800/50 px-4 py-2.5 text-sm font-semibold text-slate-300 transition-colors hover:bg-red-600/20 hover:text-red-200 hover:border-red-600/40 disabled:opacity-50"
            @click="$emit('reject', batch)"
          >
            Reject
          </button>
          <button
            type="button"
            :disabled="busy"
            class="flex-1 inline-flex items-center justify-center gap-2 rounded-lg bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-emerald-500 disabled:opacity-50"
            @click="$emit('accept', batch)"
          >
            <Icon
              v-if="busy"
              name="ph:spinner"
              class="animate-spin text-base"
            />
            {{ busy ? "Applying…" : "Accept" }}
          </button>
        </div>
      </div>
    </div>
  </Transition>
</template>

<script setup>
const props = defineProps({
  batch: { type: Object, default: null },
  pendingCount: { type: Number, default: 1 },
  currentIndex: { type: Number, default: 0 },
  busy: { type: Boolean, default: false },
  errorMessage: { type: String, default: "" },
});

defineEmits(["accept", "reject", "dismiss"]);

const items = computed(() => props.batch?.items || []);
const folderItems = computed(() =>
  items.value.filter((item) => item.kind === "create_folder"),
);
const paperItems = computed(() =>
  items.value.filter((item) => item.kind === "import_pdf"),
);

const summaryLine = computed(() => {
  const folders = folderItems.value.length;
  const papers = paperItems.value.length;
  const parts = [];
  if (folders) parts.push(`${folders} folder${folders === 1 ? "" : "s"}`);
  if (papers) parts.push(`${papers} paper${papers === 1 ? "" : "s"}`);
  const what = parts.join(" and ") || "no changes";
  return `Create ${what}. Nothing is added until you accept.`;
});

function paperTitle(item) {
  const title = (item.payload.title || "").trim();
  if (title) return title;
  if (item.payload.url) {
    try {
      const url = new URL(item.payload.url);
      const last = url.pathname.split("/").filter(Boolean).pop();
      return last || item.payload.url;
    } catch {
      return item.payload.url;
    }
  }
  if (item.payload.local_path) {
    const parts = item.payload.local_path.split(/[/\\]/).filter(Boolean);
    return parts.pop() || item.payload.local_path;
  }
  return "Untitled paper";
}

function sourceBadge(item) {
  const source =
    item.payload.source ||
    (item.payload.url
      ? "url"
      : item.payload.local_path
        ? "local_path"
        : "file");
  if (source === "url") {
    return { label: "URL", class: "bg-sky-500/10 text-sky-300" };
  }
  if (source === "local_path") {
    return { label: "Local file", class: "bg-amber-500/10 text-amber-300" };
  }
  return { label: "File", class: "bg-emerald-500/10 text-emerald-300" };
}
</script>

<style scoped>
.modal-fade-enter-active,
.modal-fade-leave-active {
  transition: opacity 0.2s ease, transform 0.2s ease;
}

.modal-fade-enter-from,
.modal-fade-leave-to {
  opacity: 0;
  transform: scale(0.95);
}
</style>
