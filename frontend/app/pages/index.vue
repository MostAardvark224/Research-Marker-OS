<template>
  <main
    :class="`w-screen h-screen overflow-hidden flex flex-col ${colorScheme.containerBg} ${colorScheme.textPrimary}`"
    @click="closeMenus"
  >
    <div
      v-if="isUploading"
      class="fixed inset-0 z-[100] flex flex-col items-center justify-center bg-black/80 backdrop-blur-sm px-6"
      :class="uploadPhase === 'toc' ? 'cursor-default' : 'cursor-wait'"
      @click.stop
    >
      <div class="w-full max-w-lg rounded-2xl border border-white/10 bg-slate-950/90 p-6 shadow-2xl">
        <Icon
          name="material-symbols:progress-activity"
          class="mx-auto mb-4 text-5xl text-blue-500 animate-spin"
        />
        <h3 class="text-center text-xl font-semibold text-white">
          {{ uploadPhase === "toc" ? "Extracting table of contents" : "Uploading papers" }}
        </h3>
        <p class="mt-2 text-center text-sm text-slate-400">
          {{
            uploadPhase === "toc"
              ? tocUploadStatusLabel
              : "Please wait while the PDF is saved to your library."
          }}
        </p>
        <div class="mt-5 h-2 overflow-hidden rounded-full bg-white/10">
          <div
            class="h-full rounded-full bg-blue-500 transition-all duration-500"
            :class="{ 'animate-pulse': uploadPhase === 'uploading' || tocUploadOverallProgress < 8 }"
            :style="{ width: `${uploadPhase === 'uploading' ? 18 : tocUploadOverallProgress}%` }"
          ></div>
        </div>
        <p class="mt-2 text-center text-xs font-medium tabular-nums text-slate-300">
          {{ uploadPhase === "uploading" ? "Uploading…" : `${tocUploadOverallProgress}%` }}
        </p>
        <ul
          v-if="uploadPhase === 'toc' && tocUploadJobs.length"
          class="mt-4 max-h-40 space-y-2 overflow-y-auto text-left"
        >
          <li
            v-for="job in tocUploadJobs"
            :key="job.id"
            class="rounded-lg border border-white/5 bg-white/5 px-3 py-2"
          >
            <p class="truncate text-xs font-medium text-slate-200">{{ job.title }}</p>
            <p class="mt-0.5 truncate text-[11px] text-slate-500">
              {{ job.toc_progress_message || job.toc_status }}
            </p>
          </li>
        </ul>
        <p v-if="tocStallWarning" class="mt-3 text-center text-xs leading-relaxed text-amber-300/90">
          {{ tocStallWarning }}
        </p>
        <button
          v-if="uploadPhase === 'toc'"
          type="button"
          class="mt-5 w-full rounded-lg border border-white/10 px-3 py-2 text-sm text-slate-300 hover:bg-white/5"
          @click="continueUploadInBackground"
        >
          Continue in background
        </button>
      </div>
    </div>

    <div class="flex-1 flex flex-col w-full h-full overflow-hidden">
      <div
        :class="`flex-1 flex flex-col overflow-hidden ${colorScheme.containerBorder} ${colorScheme.containerBg}`"
      >
        <Teleport to="body">
          <div
            v-if="topBarTip"
            ref="topBarTipEl"
            role="tooltip"
            class="pointer-events-none fixed z-[200] max-w-[min(20rem,calc(100vw-16px))] rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-[11px] font-medium leading-snug text-slate-100 shadow-lg transition-opacity duration-150"
            :class="topBarTip.ready ? 'opacity-100' : 'opacity-0'"
            :style="{ left: `${topBarTip.left}px`, top: `${topBarTip.top}px` }"
          >
            {{ topBarTip.text }}
          </div>
        </Teleport>
        <header
          ref="topBarHeader"
          @mouseover="onTopBarHover"
          @mouseleave="hideTopBarTip"
          @focusin="onTopBarHover"
          @focusout="hideTopBarTip"
          @click="hideTopBarTip"
          :class="`flex shrink-0 flex-wrap items-center justify-between gap-x-2 gap-y-2 px-3 md:px-5 py-3 border-b ${colorScheme.headerBorder} ${colorScheme.headerBg}`"
        >
          <div class="flex min-w-0 items-center gap-2">
            <h2
              v-show="!topBarTitleHidden"
              :class="`hidden shrink-0 text-sm font-semibold tracking-wide sm:block md:text-base ${colorScheme.headerText}`"
            >
              Research Marker
            </h2>

            <div class="flex shrink-0 items-center gap-1 sm:ml-1 sm:gap-2">
              <button
                data-tip="Settings: AI providers, note sync and updates"
                type="button"
                aria-label="Settings"
                @click="showSettings = true"
                class="group relative flex items-center"
              >
                <Icon
                  name="material-symbols:settings"
                  :class="`${topBarBtnIcon} ${colorScheme.headerText} group-hover:text-blue-400 transition-colors`"
                />
              </button>
              <button
                data-tip="Open the project page on GitHub"
                type="button"
                aria-label="Open the Research Marker project page"
                @click="openProjectPage"
                class="group relative flex items-center"
              >
                <Icon
                  name="uil:github"
                  :class="`${topBarBtnIcon} ${colorScheme.headerText} group-hover:text-gray-400 transition-colors`"
                />
              </button>
            </div>

            <div ref="topBarActions" class="flex min-w-0 items-center gap-1.5 sm:gap-2">
              <button
                data-tip="Create a new note in the current folder"
                type="button"
                @click="openNewNoteModal(activeFolderId)"
                :class="[topBarBtn, colorScheme.btnNote, colorScheme.btnNoteHover]"
                aria-label="Create a new note"
              >
                <Icon
                  name="ph:note-pencil"
                  :class="[topBarBtnIcon, colorScheme.btnPrimaryText]"
                />
                <span :class="[topBarBtnLabel, colorScheme.btnPrimaryText]">
                  New Note
                </span>
              </button>

              <button

                data-tip="Upload PDF papers from your computer"
                type="button"
                @click="showUpload = true"
                :class="[topBarBtn, colorScheme.btnPrimary, colorScheme.btnPrimaryHover]"
                aria-label="Upload Papers"
              >
                <Icon
                  name="material-symbols:upload-sharp"
                  :class="[topBarBtnIcon, colorScheme.btnPrimaryText]"
                />
                <span :class="[topBarBtnLabel, colorScheme.btnPrimaryText]">
                  Upload Papers
                </span>
              </button>

              <NuxtLink

                data-tip="Browse and search everything in your knowledge base"
                to="/knowledge-base"
                :class="[topBarBtn, colorScheme.btnSecondary, colorScheme.btnSecondaryHover]"
                aria-label="Knowledge Index"
              >
                <Icon
                  name="material-symbols:book-ribbon-outline"
                  :class="[topBarBtnIcon, colorScheme.btnPrimaryText]"
                />
                <span :class="[topBarBtnLabel, colorScheme.btnPrimaryText]">
                  Knowledge Index
                </span>
              </NuxtLink>

              <NuxtLink

                data-tip="See your papers grouped by topic, with gaps and recommendations"
                to="/knowledge-base/smart-collections"
                :class="[topBarBtn, colorScheme.btnSmart, colorScheme.btnSmartHover]"
                aria-label="Smart Collections"
              >
                <Icon
                  name="carbon:network-4"
                  :class="[topBarBtnIcon, colorScheme.btnPrimaryText]"
                />
                <span :class="[topBarBtnLabel, colorScheme.btnPrimaryText]">
                  Smart Collections
                </span>
              </NuxtLink>

              <button

                data-tip="Review papers recommended by Scholar Inbox"
                type="button"
                @click="showScholarInbox = true"
                :class="[topBarBtn, colorScheme.btnTertiary, colorScheme.btnTertiaryHover]"
                aria-label="Scholar Inbox"
              >
                <Icon
                  name="material-symbols:school"
                  :class="[topBarBtnIcon, colorScheme.btnPrimaryText]"
                />
                <span :class="[topBarBtnLabel, colorScheme.btnPrimaryText]">
                  Scholar Inbox
                </span>
              </button>

              <button

                data-tip="Import a paper by arXiv link or ID"
                type="button"
                @click="showArxivImport = true"
                :class="[topBarBtn, colorScheme.btnArxiv, colorScheme.btnArxivHover]"
                aria-label="Import from arXiv"
              >
                <Icon
                  name="academicons:arxiv"
                  :class="[topBarBtnIcon, colorScheme.btnPrimaryText]"
                />
                <span :class="[topBarBtnLabel, colorScheme.btnPrimaryText]">
                  From arXiv
                </span>
              </button>
            </div>
          </div>

          <div ref="topBarControls" class="ml-auto flex shrink-0 items-center gap-2">
            <input
              v-model="searchQuery"
              type="text"
              placeholder="Search title…"
              :class="`hidden w-28 sm:block 2xl:w-44 ${colorScheme.inputBg} border ${colorScheme.inputBorder} rounded-lg px-2.5 py-1.5 text-xs ${colorScheme.inputText} ${colorScheme.inputPlaceholder} focus:outline-none focus:ring-1 ${colorScheme.inputFocusRing} ${colorScheme.inputFocusBorder}`"
            />
            <select
              v-model="sortBy"
              :class="`max-w-28 ${colorScheme.inputBg} border ${colorScheme.inputBorder} rounded-lg px-1 py-1.5 text-xs ${colorScheme.inputText} focus:outline-none focus:ring-1 ${colorScheme.inputFocusRing} ${colorScheme.inputFocusBorder}`"
            >
              <option value="custom">Custom order</option>
              <option value="newest">Newest first</option>
              <option value="oldest">Oldest first</option>
              <option value="title">Title A–Z</option>
            </select>
          </div>
        </header>

        <div class="flex flex-1 min-h-0">
          <aside
            :class="`w-56 sm:w-60 md:w-64 border-r ${colorScheme.sidebarBorder} ${colorScheme.sidebarBg} p-3 md:p-4 flex flex-col`"
          >
            <div class="flex items-center justify-between mb-3">
              <h3
                :class="`text-sm font-semibold uppercase tracking-wide ${colorScheme.sidebarText}`"
              >
                Folders
              </h3>
              <Icon
                name="material-symbols:create-new-folder"
                :class="`text-xl ${colorScheme.sidebarText} ${colorScheme.sidebarTextHover} cursor-pointer transition-colors`"
                @click.stop="startCreatingFolder"
                title="New Folder"
              />
            </div>

            <div class="folder-tree-scroll min-h-0 flex-1 overflow-y-auto space-y-0.5">
              <div
                v-if="isCreatingFolder"
                :class="`flex items-center px-3 py-1.5 rounded-lg ${colorScheme.folderCountBg} border ${colorScheme.inputBorder} mb-1`"
              >
                <Icon
                  name="material-symbols:folder-open-rounded"
                  :class="`text-lg ${colorScheme.inputFocusText} mr-2 flex-shrink-0`"
                />
                <input
                  v-model="newFolderName"
                  v-focus
                  type="text"
                  :class="`bg-transparent border-none outline-none text-sm ${colorScheme.inputText} w-full ${colorScheme.inputPlaceholder}`"
                  placeholder="Folder name..."
                  @keydown.enter="finishCreatingFolder"
                  @keydown.esc="cancelCreatingFolder"
                  @blur="finishCreatingFolder"
                />
              </div>

              <FolderTreeItem
                v-for="folder in folderList"
                :key="folder.id"
                :folder="folder"
                :depth="0"
              />

              <div class="relative mt-1">
                <div
                  @click="activateFolder(null)"
                  @dragover.prevent
                  @dragenter.prevent="activeDropFolderId = null"
                  @dragleave="activeDropFolderId = null"
                  @drop="onDrop($event, unassignedFolder)"
                  :class="[
                    'group flex items-center justify-between px-3 py-2 rounded-lg cursor-pointer transition-colors',
                    activeFolderId === null
                      ? `${colorScheme.folderActive} ${colorScheme.folderActiveText}`
                      : `${colorScheme.sidebarText} ${colorScheme.folderHover} ${colorScheme.sidebarTextHover}`,
                    activeDropFolderId === null && draggedDocSourceFolderId !== null
                      ? 'ring-1 ring-blue-500/50'
                      : '',
                  ]"
                >
                  <div class="flex items-center gap-2 overflow-hidden flex-1">
                    <Icon
                      name="material-symbols:folder-off-outline"
                      :class="[
                        'text-lg flex-shrink-0',
                        activeFolderId === null
                          ? colorScheme.folderIconActive
                          : `${colorScheme.folderIcon} ${colorScheme.folderIconHover}`,
                      ]"
                    />
                    <span class="truncate text-sm font-medium select-none">
                      Unassigned
                    </span>
                  </div>

                  <div class="flex items-center gap-1">
                    <span
                      :class="`text-xs font-mono ${colorScheme.folderCountBg} px-1.5 py-0.5 rounded ${colorScheme.folderCount}`"
                    >
                      {{ unassignedDocs.length + unassignedNotes.length }}
                    </span>
                    <div
                      :class="`h-6 w-6 flex items-center justify-center rounded ${colorScheme.folderHover} transition-colors`"
                      @click.stop="toggleFolderExpanded(null)"
                    >
                      <Icon
                        name="material-symbols:keyboard-arrow-down-rounded"
                        class="text-lg transition-transform duration-200"
                        :class="{
                          '-rotate-90': !expandedFolderIds.includes(null),
                        }"
                      />
                    </div>
                  </div>
                </div>

                <div
                  v-if="expandedFolderIds.includes(null)"
                  :class="`ml-3 pl-3 border-l ${colorScheme.sidebarBorder} overflow-hidden`"
                >
                  <div
                    v-if="unassignedDocs.length === 0 && unassignedNotes.length === 0"
                    :class="`px-2 py-1.5 text-xs ${colorScheme.textMuted} italic`"
                  >
                    Empty folder
                  </div>
                  <div
                    v-for="(doc, docIndex) in unassignedDocs"
                    :key="doc.id"
                    draggable="true"
                    @dragstart="onDragStart($event, doc, null, 'document')"
                    @dragover.prevent="onDragOverDocument(null, docIndex, 'document')"
                    @dragleave="onDragLeaveDocument"
                    @drop.prevent="onDropOnDocument($event, unassignedFolder, docIndex, 'document')"
                    @dblclick="
                      navigateToAnnotate(
                        doc.id,
                        doc.last_page,
                        doc.zoom_level ? doc.zoom_level : 100,
                      )
                    "
                    :class="[
                      `flex items-center gap-2 px-2 py-1.5 text-xs ${colorScheme.sidebarText} truncate select-none cursor-grab active:cursor-grabbing`,
                      dragOverDoc?.folderId === null && dragOverDoc?.index === docIndex && dragOverDoc?.itemType === 'document'
                        ? 'bg-blue-500/10 ring-1 ring-blue-500/30 rounded'
                        : colorScheme.sidebarTextHover,
                    ]"
                  >
                    <Icon
                      name="material-symbols:drag-indicator"
                      class="text-sm flex-shrink-0 opacity-40"
                    />
                    <AppCheckbox
                      :checked="doc.is_read"
                      :disabled="isUpdatingReadStatus(doc.id)"
                      :label="`Mark ${doc.title} as ${doc.is_read ? 'unread' : 'read'}`"
                      :title="doc.is_read ? 'Mark as unread' : 'Mark as read'"
                      size="small"
                      @change.stop="setDocumentRead(doc, $event)"
                    />
                    <span class="truncate">{{ doc.title }}</span>
                  </div>
                  <div
                    v-for="(note, noteIndex) in unassignedNotes"
                    :key="`note-${note.id}`"
                    draggable="true"
                    @dragstart="onDragStart($event, note, null, 'note')"
                    @dragover.prevent="onDragOverDocument(null, noteIndex, 'note')"
                    @dragleave="onDragLeaveDocument"
                    @drop.prevent="onDropOnDocument($event, unassignedFolder, noteIndex, 'note')"
                    @dblclick="navigateToNote(note.id)"
                    :class="[
                      `flex items-center gap-2 px-2 py-1.5 text-xs ${colorScheme.sidebarText} truncate select-none cursor-grab active:cursor-grabbing`,
                      dragOverDoc?.folderId === null && dragOverDoc?.index === noteIndex && dragOverDoc?.itemType === 'note'
                        ? 'bg-blue-500/10 ring-1 ring-blue-500/30 rounded'
                        : colorScheme.sidebarTextHover,
                    ]"
                  >
                    <Icon
                      name="material-symbols:drag-indicator"
                      class="text-sm flex-shrink-0 opacity-40"
                    />
                    <Icon name="ph:notebook" class="shrink-0 text-indigo-400" />
                    <span class="truncate">{{ note.title }}</span>
                  </div>
                </div>
              </div>
            </div>
          </aside>

          <div class="flex-1 p-3 md:p-4 flex flex-col min-h-0">
            <div
              v-if="isLibraryLoading"
              :class="`flex-1 flex flex-col items-center justify-center text-center ${colorScheme.emptyBg} px-4`"
            >
              <Icon
                name="material-symbols:progress-activity"
                class="text-4xl text-indigo-400 animate-spin mb-3"
              />
              <p
                :class="`text-sm md:text-base ${colorScheme.emptyText} font-medium`"
              >
                Loading library…
              </p>
            </div>

            <div
              v-else-if="!hasPapers && !hasNotes"
              :class="`flex-1 flex flex-col items-center justify-center text-center border border-dashed ${colorScheme.emptyBorder} rounded-2xl ${colorScheme.emptyBg} px-4`"
            >
              <p
                :class="`text-base md:text-lg ${colorScheme.emptyText} font-medium`"
              >
                No past papers or notes found.
              </p>
              <p :class="`mt-2 text-sm ${colorScheme.emptySubtext} max-w-md`">
                Upload a paper, create a note, or select a different folder.
              </p>
              <button
                type="button"
                class="mt-4 inline-flex items-center gap-2 rounded-lg bg-indigo-500 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-400"
                @click="openNewNoteModal(activeFolderId)"
              >
                <Icon name="ph:plus" /> New note here
              </button>
              <button
                type="button"
                :class="`mt-2 inline-flex items-center gap-2 rounded-lg px-3 py-2 text-xs font-semibold ${colorScheme.btnPrimary} ${colorScheme.btnPrimaryText} ${colorScheme.btnPrimaryHover}`"
                @click="showUpload = true"
              >
                <Icon name="material-symbols:upload-sharp" /> Upload paper
              </button>
            </div>

            <div v-else class="flex-1 flex flex-col gap-3 min-h-0">
              <template v-if="hasPapers">
              <div class="flex min-h-8 items-center justify-between gap-3 text-xs">
                <div class="flex min-w-0 items-center gap-2">
                  <p :class="`${colorScheme.textSecondary} flex-shrink-0`">
                    Showing
                    <span :class="`font-semibold ${colorScheme.textPrimary}`">
                      {{ filteredPapers.length }}
                    </span>
                    paper<span v-if="filteredPapers.length !== 1">s</span>
                  </p>
                  <span
                    v-if="activeFolderPathSegments.length"
                    :class="`${colorScheme.textMuted} flex-shrink-0`"
                    aria-hidden="true"
                  >
                    ·
                  </span>
                  <nav
                    v-if="activeFolderPathSegments.length"
                    class="flex min-w-0 items-center gap-1 overflow-hidden"
                    :title="activeFolderPathSegments.join(' / ')"
                    aria-label="Current folder path"
                  >
                    <Icon
                      name="material-symbols:folder-open-rounded"
                      :class="`${colorScheme.folderIcon} flex-shrink-0 text-sm`"
                    />
                    <template
                      v-for="(segment, segIndex) in activeFolderPathSegments"
                      :key="segIndex"
                    >
                      <Icon
                        v-if="segIndex > 0"
                        name="material-symbols:chevron-right"
                        :class="`${colorScheme.textMuted} flex-shrink-0 text-sm`"
                      />
                      <span
                        :class="[
                          'truncate',
                          segIndex === activeFolderPathSegments.length - 1
                            ? `font-semibold ${colorScheme.textPrimary}`
                            : colorScheme.textSecondary,
                        ]"
                      >
                        {{ segment }}
                      </span>
                    </template>
                  </nav>
                </div>
                <Transition name="bulk-actions">
                  <div
                    v-if="selectedPaperCount"
                    class="flex flex-wrap items-center justify-end gap-1.5 rounded-lg border border-blue-500/20 bg-blue-500/10 p-1"
                  >
                    <span class="px-2 font-semibold text-blue-300">
                      {{ selectedPaperCount }} selected
                    </span>
                    <button
                      type="button"
                      class="inline-flex items-center gap-1 rounded-md px-2 py-1.5 font-medium text-slate-300 transition-colors hover:bg-blue-500/15 hover:text-white disabled:cursor-wait disabled:opacity-50"
                      :disabled="isBulkActionRunning"
                      title="Mark selected papers as read"
                      @click="setSelectedDocumentsRead(true)"
                    >
                      <Icon name="material-symbols:done-all" class="text-base text-blue-400" />
                      Mark read
                    </button>
                    <button
                      type="button"
                      class="inline-flex items-center gap-1 rounded-md px-2 py-1.5 font-medium text-slate-300 transition-colors hover:bg-slate-700/70 hover:text-white disabled:cursor-wait disabled:opacity-50"
                      :disabled="isBulkActionRunning"
                      title="Mark selected papers as unread"
                      @click="setSelectedDocumentsRead(false)"
                    >
                      <Icon name="material-symbols:remove-done" class="text-base" />
                      Mark unread
                    </button>
                    <button
                      type="button"
                      class="inline-flex items-center gap-1 rounded-md px-2 py-1.5 font-medium text-red-300 transition-colors hover:bg-red-500/15 hover:text-red-200 disabled:cursor-wait disabled:opacity-50"
                      :disabled="isBulkActionRunning"
                      title="Delete selected papers"
                      @click="promptDeleteSelected"
                    >
                      <Icon name="material-symbols:delete-outline" class="text-base" />
                      Delete
                    </button>
                  </div>
                </Transition>
              </div>

              <div
                :class="`flex-1 overflow-y-auto overflow-x-auto rounded-xl border ${colorScheme.tableBorder} ${colorScheme.tableBg}`"
              >
                <table class="min-w-full table-auto border-collapse text-sm">
                  <thead class="sticky top-0 z-10">
                    <tr
                      :class="`${colorScheme.tableHeaderBg} text-[0.7rem] md:text-xs uppercase tracking-wide ${colorScheme.tableHeaderText} border-b ${colorScheme.tableHeaderBorder}`"
                    >
                      <th scope="col" class="w-12 px-3 py-3 text-center font-semibold">
                        <AppCheckbox
                          :checked="allFilteredPapersSelected"
                          :indeterminate="someFilteredPapersSelected"
                          :disabled="isBulkActionRunning"
                          label="Select all visible papers"
                          title="Select all visible papers"
                          @change.stop="toggleAllFilteredPapers"
                        />
                      </th>
                      <th
                        scope="col"
                        class="px-4 py-3 text-left w-14 font-semibold"
                      ></th>
                      <th
                        scope="col"
                        class="px-4 py-3 text-left font-semibold min-w-[10rem]"
                      >
                        Title
                      </th>
                      <th
                        scope="col"
                        class="px-4 py-3 text-left font-semibold min-w-[10rem]"
                      >
                        Uploaded At
                      </th>
                      <th
                        scope="col"
                        class="px-4 py-3 text-center font-semibold min-w-[10rem]"
                      >
                        Ran OCR
                      </th>
                      <th
                        scope="col"
                        class="px-4 py-3 text-center font-semibold w-20"
                      >
                        Read
                      </th>
                      <th
                        scope="col"
                        class="px-4 py-3 text-center font-semibold w-24"
                      >
                        Actions
                      </th>
                    </tr>
                  </thead>
                  <tbody class="cursor-pointer">
                    <tr
                      v-for="(paper, index) in filteredPapers"
                      :key="paper.id"
                      :draggable="sortBy === 'custom' && !searchQuery.trim()"
                      @dragstart="onTableDragStart($event, paper, index)"
                      @dragover.prevent="onTableDragOver(index)"
                      @drop.prevent="onTableDrop($event, index)"
                      @dblclick="
                        navigateToAnnotate(
                          paper.id,
                          paper.last_page,
                          paper.zoom_level ? paper.zoom_level : 100,
                        )
                      "
                      :class="[
                        `border-b ${colorScheme.tableRowBorder} ${colorScheme.tableRowHover} transition-colors cursor-grab active:cursor-grabbing`,
                        index % 2 === 0
                          ? `${colorScheme.tableRowEven}`
                          : `${colorScheme.tableRowOdd}`,
                        selectedPaperIds.has(paper.id)
                          ? 'bg-blue-500/10 ring-1 ring-inset ring-blue-500/20'
                          : '',
                        tableDragOverIndex === index ? 'ring-1 ring-inset ring-blue-500/40' : '',
                      ]"
                    >
                      <td class="px-3 py-3 text-center align-middle">
                        <AppCheckbox
                          :checked="selectedPaperIds.has(paper.id)"
                          :disabled="isBulkActionRunning"
                          :label="`Select ${paper.title}`"
                          :title="selectedPaperIds.has(paper.id) ? 'Deselect paper' : 'Select paper'"
                          @change.stop="togglePaperSelection(paper.id, $event)"
                        />
                      </td>
                      <td
                        :class="`px-3 py-3 text-sm ${colorScheme.tableCellText} align-middle`"
                      >
                        <span
                          :class="`inline-flex h-7 w-7 items-center justify-center rounded-full ${colorScheme.tableCellNumber} border ${colorScheme.tableCellNumberBorder} font-mono text-xs`"
                        >
                          {{ index + 1 }}
                        </span>
                      </td>

                      <td class="px-4 py-3 align-middle max-w-xs md:max-w-sm">
                        <div class="flex flex-col gap-0.5">
                          <input
                            v-if="paperToRename?.id === paper.id"
                            v-model="newPaperTitle"
                            type="text"
                            v-focus
                            @keydown.enter="confirmRename"
                            @keydown.esc="cancelRename"
                            :class="`${colorScheme.inputBg} border ${colorScheme.inputBorder} rounded-lg px-2.5 py-1.5 text-sm ${colorScheme.inputText} ${colorScheme.inputPlaceholder} focus:outline-none focus:ring-1 ${colorScheme.inputFocusRing} ${colorScheme.inputFocusBorder} w-full`"
                          />
                          <p
                            v-else
                            :class="`font-medium ${colorScheme.tableTitleText} truncate cursor-text`"
                            :title="paper.title"
                          >
                            {{ paper.title }}
                          </p>
                          <div
                            v-if="isTocInProgress(paper)"
                            class="mt-1.5 pr-4"
                          >
                            <div class="h-1 overflow-hidden rounded-full bg-white/10">
                              <div
                                class="h-full rounded-full bg-blue-500 transition-all duration-500"
                                :class="{ 'animate-pulse': paper.toc_status === 'queued' }"
                                :style="{ width: `${tocProgressForPaper(paper)}%` }"
                              ></div>
                            </div>
                            <p class="mt-1 truncate text-[10px] text-slate-500">
                              {{ paper.toc_progress_message || "Extracting table of contents…" }}
                            </p>
                          </div>
                        </div>
                      </td>

                      <td
                        :class="`px-4 py-3 text-xs md:text-sm ${colorScheme.tableDate} align-middle whitespace-nowrap`"
                      >
                        {{ formatDate(paper.uploaded_at) }}
                      </td>

                      <td class="px-4 py-3 text-center align-middle">
                        <div
                          v-if="paper.searchable"
                          :class="`inline-flex h-7 w-7 items-center justify-center rounded-full ${colorScheme.tableCellNumber} border ${colorScheme.tableCellNumberBorder} font-mono text-xs`"
                        >
                          <Icon
                            name="material-symbols:check-small"
                            class="text-lg text-green-500"
                          />
                        </div>
                        <div
                          v-else
                          :class="`inline-flex h-7 w-7 items-center justify-center rounded-full ${colorScheme.tableCellNumber} border ${colorScheme.tableCellNumberBorder} font-mono text-xs`"
                        >
                          <Icon
                            name="material-symbols:close-small-outline"
                            class="text-lg text-red-500"
                          />
                        </div>
                      </td>

                      <td class="px-4 py-3 text-center align-middle">
                        <AppCheckbox
                          :checked="paper.is_read"
                          :disabled="isUpdatingReadStatus(paper.id)"
                          :label="`Mark ${paper.title} as ${paper.is_read ? 'unread' : 'read'}`"
                          :title="paper.is_read ? 'Mark as unread' : 'Mark as read'"
                          @change.stop="setDocumentRead(paper, $event)"
                        />
                      </td>

                      <td
                        class="px-4 py-3 text-center align-middle whitespace-nowrap"
                      >
                        <div class="flex items-center justify-center gap-1">
                          <template v-if="paperToRename?.id === paper.id">
                            <button
                              :class="`group inline-flex h-8 w-8 items-center justify-center rounded-lg ${colorScheme.actionBtnConfirmHover} transition-all duration-200`"
                              title="Confirm Rename"
                              @click="confirmRename"
                            >
                              <Icon
                                name="material-symbols:check-small"
                                :class="`text-2xl ${colorScheme.actionIconDefault} ${colorScheme.actionIconConfirmHover} transition-colors`"
                              />
                            </button>
                            <button
                              :class="`group inline-flex h-8 w-8 items-center justify-center rounded-lg ${colorScheme.actionBtnDeleteHover} transition-all duration-200`"
                              title="Cancel Rename"
                              @click="cancelRename"
                            >
                              <Icon
                                name="material-symbols:close-small-outline"
                                :class="`text-2xl ${colorScheme.actionIconDefault} ${colorScheme.actionIconDeleteHover} transition-colors`"
                              />
                            </button>
                          </template>
                          <template v-else>
                            <button
                              :class="`group inline-flex h-8 w-8 items-center justify-center rounded-lg ${colorScheme.actionBtnEditHover} transition-all duration-200`"
                              title="Rename Paper"
                              @click="initializeRename(paper)"
                            >
                              <Icon
                                name="material-symbols:edit-outline"
                                :class="`text-lg ${colorScheme.actionIconDefault} ${colorScheme.actionIconEditHover} transition-colors`"
                              />
                            </button>
                            <button
                              :class="`group inline-flex h-8 w-8 items-center justify-center rounded-lg ${colorScheme.actionBtnDeleteHover} transition-all duration-200`"
                              title="Delete Paper"
                              @click="promptDeletePaper(paper)"
                            >
                              <Icon
                                name="material-symbols:delete-outline"
                                :class="`text-lg ${colorScheme.actionIconDefault} ${colorScheme.actionIconDeleteHover} transition-colors`"
                              />
                            </button>
                          </template>
                        </div>
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
              </template>

              <div class="shrink-0 flex flex-col gap-2">
                <div class="flex min-h-8 items-center justify-between gap-3 text-xs">
                  <p :class="`${colorScheme.textSecondary}`">
                    <span :class="`font-semibold ${colorScheme.textPrimary}`">
                      {{ filteredNotes.length }}
                    </span>
                    note<span v-if="filteredNotes.length !== 1">s</span>
                  </p>
                  <button
                    type="button"
                    class="inline-flex items-center gap-1 rounded-md bg-indigo-500/15 px-2 py-1.5 font-medium text-indigo-300 transition-colors hover:bg-indigo-500/25"
                    @click="openNewNoteModal(activeFolderId)"
                  >
                    <Icon name="ph:plus" /> New note
                  </button>
                </div>

                <div
                  v-if="hasNotes"
                  :class="`grid max-h-56 grid-cols-2 gap-2 overflow-y-auto rounded-xl border ${colorScheme.tableBorder} ${colorScheme.tableBg} p-2 sm:grid-cols-3 lg:grid-cols-4`"
                >
                  <div
                    v-for="(note, noteIndex) in filteredNotes"
                    :key="note.id"
                    draggable="true"
                    @dragstart="onDragStart($event, note, activeFolderId, 'note')"
                    @dragover.prevent="onDragOverDocument(activeFolderId, noteIndex, 'note')"
                    @dragleave="onDragLeaveDocument"
                    @drop.prevent="onDropOnDocument($event, findFolderById(folderList, activeFolderId) || unassignedFolder, noteIndex, 'note')"
                    @dblclick="navigateToNote(note.id)"
                    :class="[
                      'group relative flex cursor-grab flex-col gap-1 rounded-lg border p-2.5 text-xs transition-colors active:cursor-grabbing',
                      dragOverDoc?.folderId === activeFolderId && dragOverDoc?.index === noteIndex && dragOverDoc?.itemType === 'note'
                        ? 'border-blue-500/50 bg-blue-500/10'
                        : `${colorScheme.tableBorder} hover:bg-white/5`,
                    ]"
                  >
                    <button
                      type="button"
                      class="absolute right-1.5 top-1.5 rounded p-1 text-slate-600 opacity-0 transition hover:bg-red-500/10 hover:text-red-400 group-hover:opacity-100"
                      title="Delete note"
                      @click.stop="deleteNoteFromLibrary(note)"
                    >
                      <Icon name="ph:trash" class="text-sm" />
                    </button>
                    <div class="flex items-center gap-1.5 pr-5">
                      <Icon name="ph:notebook" class="shrink-0 text-indigo-400" />
                      <span :class="`truncate font-medium ${colorScheme.textPrimary}`">{{ note.title }}</span>
                    </div>
                    <p :class="`line-clamp-2 ${colorScheme.textSecondary}`">
                      {{ notePreview(note.content) }}
                    </p>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <ScholarInboxModal
      v-if="showScholarInbox"
      @close="showScholarInbox = false"
      @imported="onScholarInboxImported"
    />

    <ArxivUploadModal
      v-if="showArxivImport"
      :folders="folderList"
      @close="showArxivImport = false"
      @imported="onArxivImported"
    />

    <NewNoteModal
      v-if="showNewNote"
      :folders="folderList"
      :default-folder-id="newNoteFolderId"
      @close="showNewNote = false"
      @created="onNoteCreated"
      @imported="onNotesImported"
    />

    <SettingsModal v-if="showSettings" @close="showSettings = false" />

    <FileUploadModal
      v-if="showUpload"
      @close="showUpload = false"
      @files-selected="onModalFileSelection"
    />

    <DeletePaperModal
      v-if="showDeleteModal"
      :paper-title="papersToDelete[0]?.title"
      :paper-count="papersToDelete.length"
      @close="closeDeleteModal"
      @confirm="deletePaper"
    />

    <DeleteFolderModal
      v-if="showDeleteFolderModal"
      :folder-name="folderToDelete?.name"
      :has-subfolders="(folderToDelete?.subfolders?.length || 0) > 0"
      @close="showDeleteFolderModal = false"
      @confirm="confirmDeleteFolder"
    />

    <AgentEditReviewModal
      :batch="currentAgentBatch"
      :pending-count="agentEditBatches.length"
      :current-index="0"
      :busy="agentEditBusy"
      :error-message="agentEditError"
      @accept="acceptAgentBatch"
      @reject="rejectAgentBatch"
      @dismiss="dismissAgentReview"
    />
  </main>
</template>

<script setup>
import { useNotificationStore } from "~~/stores/useNotificationStore";

const {
  public: { apiBaseURL },
} = useRuntimeConfig();

function openProjectPage() {
  window.electronAPI?.openProjectPage?.();
}

// Colors
const colorScheme = ref({
  bgGradientFrom: "from-slate-950",
  bgGradientVia: "via-slate-925",
  bgGradientTo: "to-black",

  containerBorder: "border-slate-800",
  containerBg: "bg-slate-950",

  headerBorder: "border-slate-800",
  headerBg: "bg-slate-900/90",
  headerText: "text-slate-100",

  btnPrimary: "bg-blue-600",
  btnPrimaryHover: "hover:bg-blue-700",
  btnPrimaryText: "text-white",

  btnNote: "bg-violet-600",
  btnNoteHover: "hover:bg-violet-700",

  btnSecondary: "bg-emerald-600",
  btnSecondaryHover: "hover:bg-green-700",

  btnSmart: "bg-purple-600",
  btnSmartHover: "hover:bg-purple-700",

  btnTertiary: "bg-black",
  btnTertiaryHover: "hover:bg-gray-800",

  btnArxiv: "bg-red-800",
  btnArxivHover: "hover:bg-red-900",

  inputBg: "bg-slate-900",
  inputBorder: "border-slate-700",
  inputText: "text-slate-200",
  inputPlaceholder: "placeholder:text-slate-600",
  inputFocusRing: "focus:ring-blue-500/50",
  inputFocusBorder: "focus:border-blue-500/50",
  inputFocusText: "text-blue-500",

  sidebarBorder: "border-slate-800",
  sidebarBg: "bg-slate-950",
  sidebarText: "text-slate-400",
  sidebarTextHover: "hover:text-slate-100",

  folderActive: "bg-slate-800",
  folderActiveText: "text-blue-100",
  folderIcon: "text-slate-600",
  folderIconHover: "group-hover:text-slate-400",
  folderIconActive: "text-blue-400",
  folderHover: "hover:bg-slate-900",
  folderCount: "text-slate-500",
  folderCountBg: "bg-slate-900",

  tableBorder: "border-slate-800",
  tableBg: "bg-slate-950",
  tableHeaderBg: "bg-slate-900",
  tableHeaderText: "text-slate-400",
  tableHeaderBorder: "border-slate-800",
  tableRowBorder: "border-slate-800/50",
  tableRowHover: "hover:bg-slate-900",
  tableRowEven: "bg-slate-950",
  tableRowOdd: "bg-slate-900/50",
  tableCellText: "text-slate-300",
  tableCellNumber: "bg-slate-800",
  tableCellNumberBorder: "border-slate-700",
  tableTitleText: "text-slate-100",
  tableDate: "text-slate-400",

  actionIconDefault: "text-slate-500",
  actionBtnEditHover: "hover:bg-blue-500/10",
  actionIconEditHover: "group-hover:text-blue-400",
  actionBtnDeleteHover: "hover:bg-red-500/10",
  actionIconDeleteHover: "group-hover:text-red-400",
  actionBtnConfirmHover: "hover:bg-emerald-500/10",
  actionIconConfirmHover: "group-hover:text-emerald-400",

  emptyBorder: "border-slate-800",
  emptyBg: "bg-slate-900/20",
  emptyText: "text-slate-200",
  emptySubtext: "text-slate-500",

  textPrimary: "text-slate-100",
  textSecondary: "text-slate-400",
  textMuted: "text-slate-600",
});

// Every top-bar action shares one shape so the row stays uniform and scales
// down together. Icons get an explicit square box rather than a font size
// because the buttons draw from different icon sets (material-symbols,
// phosphor, academicons) whose glyphs fill their viewBox differently and so
// render at visibly different sizes for the same `text-*`.
// Densities go from roomiest to icon-only; fitTopBar picks the first that fits
// the real header width, so labels survive as long as they physically can.
const TOP_BAR_DENSITIES = [
  { btn: "gap-2 px-3 py-2", icon: "size-5", label: "text-xs" },
  { btn: "gap-1.5 px-2 py-1.5", icon: "size-[18px]", label: "text-[11px]" },
  { btn: "gap-1 px-1.5 py-1.5", icon: "size-4", label: "text-[10px]" },
  { btn: "gap-1 px-1.5 py-1.5", icon: "size-4", label: "text-[10px]", hideTitle: true },
  { btn: "p-1.5 sm:p-2", icon: "size-[18px] sm:size-5", label: "hidden", hideTitle: true },
];
const ICON_ONLY_DENSITY = TOP_BAR_DENSITIES.length - 1;
const topBarDensity = ref(0);
const topBarHeader = ref(null);
const topBarActions = ref(null);
const topBarControls = ref(null);

const topBarLevel = computed(() => TOP_BAR_DENSITIES[topBarDensity.value]);
const topBarBtn = computed(
  () =>
    // Only colours animate: a size transition would make fitTopBar measure mid-animation.
    `group relative flex shrink-0 items-center rounded-lg transition-colors duration-200 ${topBarLevel.value.btn}`
);
const topBarBtnIcon = computed(() => `shrink-0 ${topBarLevel.value.icon}`);
const topBarBtnLabel = computed(
  () => `font-semibold leading-none whitespace-nowrap ${topBarLevel.value.label}`
);
const topBarTitleHidden = computed(() => Boolean(topBarLevel.value.hideTitle));
// One shared tooltip, positioned in viewport space so it can be clamped on
// screen; per-button tooltips centred under edge buttons ran off the window.
const topBarTip = ref(null);
const topBarTipEl = ref(null);
let topBarTipTarget = null;
let topBarTipTimer = 0;

const showTopBarTip = (target) => {
  if (target === topBarTipTarget) return;
  topBarTipTarget = target;
  clearTimeout(topBarTipTimer);
  topBarTip.value = null;
  if (!target) return;
  topBarTipTimer = setTimeout(async () => {
    const box = target.getBoundingClientRect();
    topBarTip.value = { text: target.dataset.tip, left: 0, top: box.bottom + 8, ready: false };
    await nextTick();
    const el = topBarTipEl.value;
    if (!el || topBarTipTarget !== target) return;
    const width = el.offsetWidth;
    const centred = box.left + box.width / 2 - width / 2;
    const left = Math.min(Math.max(centred, 8), window.innerWidth - width - 8);
    topBarTip.value = { ...topBarTip.value, left, ready: true };
  }, 200);
};

const onTopBarHover = (event) => showTopBarTip(event.target.closest?.("[data-tip]") || null);
const hideTopBarTip = () => showTopBarTip(null);

const topBarFits = (requireOneRow) => {
  const header = topBarHeader.value;
  const actions = topBarActions.value;
  const controls = topBarControls.value;
  if (!header || !actions?.lastElementChild || !controls) return true;
  const headerBox = header.getBoundingClientRect();
  const limit = headerBox.right - parseFloat(getComputedStyle(header).paddingRight);
  const actionsBox = actions.getBoundingClientRect();
  if (actions.lastElementChild.getBoundingClientRect().right > limit + 0.5) return false;
  return !requireOneRow || controls.getBoundingClientRect().top < actionsBox.bottom;
};

// Prefer one row at the largest density; if nothing fits on one row, let the
// search/sort controls wrap before giving up on labels entirely.
let topBarFitRun = 0;
const fitTopBar = async () => {
  const run = ++topBarFitRun;
  for (const requireOneRow of [true, false]) {
    for (let level = 0; level < ICON_ONLY_DENSITY; level += 1) {
      topBarDensity.value = level;
      await nextTick();
      // A newer resize started its own pass; let that one decide.
      if (run !== topBarFitRun) return;
      if (topBarFits(requireOneRow)) return;
    }
  }
  topBarDensity.value = ICON_ONLY_DENSITY;
};

let topBarFrame = 0;
const scheduleTopBarFit = () => {
  hideTopBarTip();
  cancelAnimationFrame(topBarFrame);
  topBarFrame = requestAnimationFrame(fitTopBar);
};

const vFocus = {
  mounted: (el) => el.focus(),
};

// State vars
const isUploading = ref(false);
const uploadPhase = ref("uploading");
const tocUploadJobs = ref([]);
const tocStallWarning = ref("");
let uploadTocPollTimer = null;
let libraryTocPollTimer = null;
let tocWaitStartedAt = 0;
const isLibraryLoading = ref(true);
const showUpload = ref(false);
const showScholarInbox = ref(false);
const showArxivImport = ref(false);
const showSettings = ref(false);

// --- Agent edit review (MCP write proposals awaiting accept/reject) ---
const notificationStore = useNotificationStore();
const agentEditBatches = ref([]);
const agentEditBusy = ref(false);
const agentEditError = ref("");
let agentEditPollTimer = null;
const knownAgentBatchIds = new Set();

const currentAgentBatch = computed(() => agentEditBatches.value[0] || null);

async function pollAgentEdits() {
  try {
    const res = await $fetch(`${apiBaseURL}/agent-edits/`);
    const batches = Array.isArray(res?.batches) ? res.batches : [];
    agentEditBatches.value = batches;

    // Toast once when a brand-new batch shows up (modal opens automatically too).
    for (const batch of batches) {
      if (!knownAgentBatchIds.has(batch.id)) {
        knownAgentBatchIds.add(batch.id);
        notificationStore.notify({
          title: "Agent wants to update your library",
          message: `${batch.folder_count} folder(s) and ${batch.paper_count} paper(s) are waiting for your review.`,
          type: "info",
          durationMs: 0,
        });
      }
    }
  } catch (error) {
    // Backend may be briefly unavailable; stay quiet and retry on the next tick.
    console.debug("Agent-edit poll failed:", error);
  }
}

async function acceptAgentBatch(batch) {
  if (!batch || agentEditBusy.value) return;
  agentEditBusy.value = true;
  agentEditError.value = "";
  try {
    const res = await $fetch(`${apiBaseURL}/agent-edits/${batch.id}/`, {
      method: "POST",
      body: { action: "accept" },
    });
    if (res?.status === "failed") {
      // Some items couldn't be applied (e.g. a URL that 403s or isn't a real
      // PDF). Report which succeeded and surface the reasons prominently.
      const appliedPapers = (res.items || []).filter(
        (item) => item.kind === "import_pdf" && item.status === "applied",
      ).length;
      const appliedFolders = (res.items || []).filter(
        (item) => item.kind === "create_folder" && item.status === "applied",
      ).length;
      const failedItems = (res.items || []).filter(
        (item) => item.status === "failed",
      );
      agentEditError.value =
        res.error || "Some items could not be applied.";
      notificationStore.notify({
        title: "Some changes could not be applied",
        message:
          `Added ${appliedFolders} folder(s) and ${appliedPapers} paper(s). ` +
          `${failedItems.length} item(s) failed:\n` +
          failedItems
            .map((item) => {
              const label =
                item.payload?.url || item.payload?.path || item.payload?.title || "item";
              return `• ${label}: ${item.error || "failed"}`;
            })
            .join("\n"),
        type: "error",
        durationMs: 0,
      });
    } else {
      notificationStore.notify({
        title: "Library updated",
        message: `Added ${batch.folder_count} folder(s) and ${batch.paper_count} paper(s).`,
        type: "success",
      });
    }
    agentEditBatches.value = agentEditBatches.value.filter(
      (item) => item.id !== batch.id,
    );
    await fetchPastPapers();
    syncLibraryTocPolling();
  } catch (error) {
    agentEditError.value =
      error?.data?.message || error?.message || "Failed to apply the agent's changes.";
  } finally {
    agentEditBusy.value = false;
  }
}

async function rejectAgentBatch(batch) {
  if (!batch || agentEditBusy.value) return;
  agentEditBusy.value = true;
  agentEditError.value = "";
  try {
    await $fetch(`${apiBaseURL}/agent-edits/${batch.id}/`, {
      method: "POST",
      body: { action: "reject" },
    });
    agentEditBatches.value = agentEditBatches.value.filter(
      (item) => item.id !== batch.id,
    );
    notificationStore.notify({
      title: "Changes rejected",
      message: "The agent's proposed changes were discarded.",
      type: "warning",
    });
  } catch (error) {
    agentEditError.value =
      error?.data?.message || error?.message || "Failed to reject the changes.";
  } finally {
    agentEditBusy.value = false;
  }
}

function dismissAgentReview() {
  // Move the current batch to the back so the user can review others first;
  // it stays pending on the backend until explicitly accepted or rejected.
  if (agentEditBatches.value.length > 1) {
    const [first, ...rest] = agentEditBatches.value;
    agentEditBatches.value = [...rest, first];
  }
}

async function onScholarInboxImported() {
  showScholarInbox.value = false;
  await fetchPastPapers();
}

async function onArxivImported() {
  showArxivImport.value = false;
  await fetchPastPapers();
}

const filesToUpload = ref([]);
const folderList = ref([]);
const unassignedDocs = ref([]);
const unassignedNotes = ref([]);
const activeFolderId = ref(null);
const showNewNote = ref(false);
const newNoteFolderId = ref(null);

const uploadSkipOcr = ref(false);
const uploadOcrProvider = ref("paddleocr");
const uploadScrapeToc = ref(true);

const searchQuery = ref("");
const sortBy = ref("custom");

const showDeleteModal = ref(false);
const papersToDelete = ref([]);
const selectedPaperIds = reactive(new Set());
const isBulkActionRunning = ref(false);

const paperToRename = ref(null);
const newPaperTitle = ref("");
const updatingReadDocumentIds = reactive(new Set());

const isCreatingFolder = ref(false);
const newFolderName = ref("");
const creatingSubfolderParentId = ref(null);
const newSubfolderName = ref("");

const renamingFolderId = ref(null);
const renamingFolderTitle = ref("");

const activeMenuFolderId = ref(null);
const expandedFolderIds = ref([]);

const showDeleteFolderModal = ref(false);
const folderToDelete = ref(null);

const activeDropFolderId = ref(null);
const draggedDocSourceFolderId = ref(null);
const dragOverDoc = ref(null);
const tableDragOverIndex = ref(null);
const tableDragSourceIndex = ref(null);

const unassignedFolder = computed(() => ({
  id: null,
  name: "Unassigned",
  documents: unassignedDocs.value,
  notes: unassignedNotes.value,
}));

// Human-readable breadcrumb for the folder currently being viewed, e.g.
// "ML / Transformers". Empty string while the full tree is still loading.
const activeFolderPathSegments = computed(() => {
  if (activeFolderId.value === null) return ["Unassigned"];
  const idPath = findFolderPath(folderList.value, activeFolderId.value);
  if (!idPath) return [];
  const names = [];
  let level = folderList.value;
  for (const id of idPath) {
    const match = (level || []).find((folder) => folder.id === id);
    if (!match) break;
    names.push(match.name);
    level = match.subfolders || [];
  }
  return names;
});

function findFolderById(folders, folderId) {
  for (const folder of folders) {
    if (folder.id === folderId) return folder;
    if (folder.subfolders?.length) {
      const match = findFolderById(folder.subfolders, folderId);
      if (match) return match;
    }
  }
  return null;
}

function findFolderPath(folders, folderId, path = []) {
  for (const folder of folders) {
    const nextPath = [...path, folder.id];
    if (folder.id === folderId) return nextPath;
    if (folder.subfolders?.length) {
      const match = findFolderPath(folder.subfolders, folderId, nextPath);
      if (match) return match;
    }
  }
  return null;
}

function expandFolderAncestors(folderId) {
  if (folderId === null) return;
  const path = findFolderPath(folderList.value, folderId) || [];
  for (const id of path) {
    if (!expandedFolderIds.value.includes(id)) {
      expandedFolderIds.value.push(id);
    }
  }
}

// Funcs

// Dragging docs and notes — both are draggable between folders the same
// way; the `_itemType` tag on the drag payload is what tells these shared
// handlers which array/endpoint (documents vs notes) to act on.

function onDragStart(event, item, sourceFolderId, itemType = "document") {
  draggedDocSourceFolderId.value = sourceFolderId;
  event.dataTransfer.dropEffect = "move";
  event.dataTransfer.effectAllowed = "move";
  event.dataTransfer.setData(
    "application/json",
    JSON.stringify({ ...item, _sourceFolderId: sourceFolderId, _itemType: itemType }),
  );
}

function onDragOverDocument(folderId, docIndex, itemType = "document") {
  dragOverDoc.value = { folderId, index: docIndex, itemType };
}

function onDragLeaveDocument() {
  dragOverDoc.value = null;
}

async function reorderDocuments(folderId, documentIds) {
  await $fetch(`${apiBaseURL}/documents/reorder/`, {
    method: "POST",
    body: {
      folder_id: folderId,
      document_ids: documentIds,
    },
  });
  await fetchPastPapers();
}

async function reorderNotes(folderId, noteIds) {
  await $fetch(`${apiBaseURL}/notes/reorder/`, {
    method: "POST",
    body: {
      folder_id: folderId,
      note_ids: noteIds,
    },
  });
  await fetchPastPapers();
}

async function onDropOnDocument(event, folder, targetIndex, targetType = "document") {
  dragOverDoc.value = null;
  activeDropFolderId.value = null;

  const data = event.dataTransfer.getData("application/json");
  if (!data) return;

  const item = JSON.parse(data);
  const itemType = item._itemType || "document";
  const sourceFolderId =
    item._sourceFolderId !== undefined
      ? item._sourceFolderId
      : draggedDocSourceFolderId.value;
  const targetFolderId = folder.id;

  // Dropped onto the other list's row (e.g. a note dragged onto a document
  // row) — just move it into this folder, there's no shared order to splice into.
  if (itemType !== targetType) {
    if (itemType === "note") await updateNoteFolder(item, targetFolderId);
    else await updateDocumentFolder(item, targetFolderId);
    draggedDocSourceFolderId.value = null;
    return;
  }

  if (itemType === "note") {
    if (sourceFolderId === targetFolderId) {
      const notes = [...(folder.notes || [])];
      const fromIndex = notes.findIndex((n) => n.id === item.id);
      if (fromIndex === -1) return;

      const [movedNote] = notes.splice(fromIndex, 1);
      const insertIndex = fromIndex < targetIndex ? targetIndex - 1 : targetIndex;
      notes.splice(insertIndex, 0, movedNote);

      await reorderNotes(targetFolderId, notes.map((n) => n.id));
      return;
    }

    await updateNoteFolder(item, targetFolderId);
    draggedDocSourceFolderId.value = null;
    return;
  }

  if (sourceFolderId === targetFolderId) {
    const docs = [...(folder.documents || [])];
    const fromIndex = docs.findIndex((doc) => doc.id === item.id);
    if (fromIndex === -1) return;

    const [movedDoc] = docs.splice(fromIndex, 1);
    const insertIndex = fromIndex < targetIndex ? targetIndex - 1 : targetIndex;
    docs.splice(insertIndex, 0, movedDoc);

    await reorderDocuments(targetFolderId, docs.map((doc) => doc.id));
    return;
  }

  await updateDocumentFolder(item, targetFolderId);
  draggedDocSourceFolderId.value = null;
}

async function onDrop(event, targetFolder) {
  activeDropFolderId.value = null;
  dragOverDoc.value = null;

  const data = event.dataTransfer.getData("application/json");
  if (!data) return;

  const item = JSON.parse(data);
  const itemType = item._itemType || "document";
  const sourceFolderId =
    item._sourceFolderId !== undefined
      ? item._sourceFolderId
      : draggedDocSourceFolderId.value;

  if (itemType === "note") {
    const isAlreadyInFolder = (targetFolder.notes || []).some(
      (n) => n.id === item.id,
    );
    if (!isAlreadyInFolder || sourceFolderId !== targetFolder.id) {
      await updateNoteFolder(item, targetFolder.id);
    }
  } else {
    const isAlreadyInFolder = (targetFolder.documents || []).some(
      (doc) => doc.id === item.id,
    );
    if (!isAlreadyInFolder || sourceFolderId !== targetFolder.id) {
      await updateDocumentFolder(item, targetFolder.id);
    }
  }

  activeFolderId.value = targetFolder.id;
  draggedDocSourceFolderId.value = null;
}

function onTableDragStart(event, paper, index) {
  if (sortBy.value !== "custom") return;
  tableDragSourceIndex.value = index;
  event.dataTransfer.effectAllowed = "move";
  event.dataTransfer.setData("text/plain", String(paper.id));
}

function onTableDragOver(index) {
  if (sortBy.value !== "custom") return;
  tableDragOverIndex.value = index;
}

async function onTableDrop(event, targetIndex) {
  if (sortBy.value !== "custom") return;

  const sourceIndex = tableDragSourceIndex.value;
  tableDragOverIndex.value = null;
  tableDragSourceIndex.value = null;

  if (sourceIndex === null || sourceIndex === targetIndex) return;

  const docs = [...currentDocuments.value].sort(
    (a, b) =>
      (a.sort_order ?? 0) - (b.sort_order ?? 0) || (a.id ?? 0) - (b.id ?? 0),
  );
  const [movedDoc] = docs.splice(sourceIndex, 1);
  const insertIndex = sourceIndex < targetIndex ? targetIndex - 1 : targetIndex;
  docs.splice(insertIndex, 0, movedDoc);

  await reorderDocuments(activeFolderId.value, docs.map((item) => item.id));
}

// Main func that fetches all of user data, includes folders and documents
async function fetchPastPapers() {
  try {
    const res = await $fetch(`${apiBaseURL}/complete-fetch/`, {
      method: "GET",
      headers: {
        "Content-Type": "application/json",
      },
    });

    if (res && typeof res === "object") {
      folderList.value = Array.isArray(res.folders) ? res.folders : [];
      unassignedDocs.value = Array.isArray(res.Unassigned)
        ? res.Unassigned
        : [];
      unassignedNotes.value = Array.isArray(res.UnassignedNotes)
        ? res.UnassignedNotes
        : [];

      // Retrieve the last active folder from local storage
      const storedFolder = localStorage.getItem("researchMarker_lastFolder");

      if (storedFolder === "unassigned" || !storedFolder) {
        activeFolderId.value = null;
      } else {
        const existingFolder = findFolderById(
          folderList.value,
          Number(storedFolder),
        );
        activeFolderId.value = existingFolder ? existingFolder.id : null;
        if (existingFolder) {
          expandFolderAncestors(existingFolder.id);
        }
      }
    }
  } catch (error) {
    console.error("Error fetching past papers:", error);
    alert("Paper Fetch Failed.");
  } finally {
    isLibraryLoading.value = false;
  }
}

onMounted(async () => {
  window.addEventListener("resize", scheduleTopBarFit);
  document.fonts?.ready.then(scheduleTopBarFit);
  scheduleTopBarFit();
  await fetchPastPapers();
  syncLibraryTocPolling();
  pollAgentEdits();
  agentEditPollTimer = setInterval(pollAgentEdits, 4000);
});

onUnmounted(() => {
  window.removeEventListener("resize", scheduleTopBarFit);
  cancelAnimationFrame(topBarFrame);
  clearTimeout(topBarTipTimer);
  stopUploadTocPolling();
  stopLibraryTocPolling();
  if (agentEditPollTimer) clearInterval(agentEditPollTimer);
});

// DOCUMENT HANDLING FUNCS

// Handles file selection from the upload modal
async function onModalFileSelection(
  files,
  skipOcr,
  ocrProvider = "paddleocr",
  scrapeToc = true,
) {
  filesToUpload.value = files;
  uploadSkipOcr.value = skipOcr;
  uploadOcrProvider.value = ocrProvider;
  uploadScrapeToc.value = scrapeToc;

  if (files && files.length > 0) {
    showUpload.value = false;
    await sendDocuments();
  }
}

// Handles sending selected documents to the backend
async function sendDocuments() {
  if (filesToUpload.value.length === 0) {
    alert("Please select files first!");
    return;
  }

  isUploading.value = true;
  uploadPhase.value = "uploading";
  tocUploadJobs.value = [];
  tocStallWarning.value = "";

  const formData = new FormData();
  filesToUpload.value.forEach((file) => {
    formData.append("file", file);
  });

  if (activeFolderId.value !== null) {
    formData.append("folder_id", activeFolderId.value);
  }

  formData.append("skip_ocr", uploadSkipOcr.value);
  formData.append("ocr_provider", uploadOcrProvider.value);
  formData.append("scrape_toc", uploadScrapeToc.value);

  try {
    const res = await $fetch(`${apiBaseURL}/documents/`, {
      method: "POST",
      body: formData,
    });
    await fetchPastPapers();
    filesToUpload.value = [];
    const uploaded = Array.isArray(res) ? res : res ? [res] : [];
    const shouldWatchToc = uploadScrapeToc.value && uploaded.length;
    uploadSkipOcr.value = false;
    uploadOcrProvider.value = "paddleocr";
    uploadScrapeToc.value = true;

    if (shouldWatchToc) {
      uploadPhase.value = "toc";
      tocWaitStartedAt = Date.now();
      tocUploadJobs.value = uploaded;
      startUploadTocPolling();
      syncLibraryTocPolling();
      return;
    }
    isUploading.value = false;
  } catch (error) {
    console.error("Error uploading files:", error);
    alert("Upload Failed");
    isUploading.value = false;
  }
}

function isTocInProgress(paper) {
  return ["queued", "processing"].includes(paper?.toc_status);
}

function tocProgressForPaper(paper) {
  if (paper?.toc_status === "queued") return 12;
  if (paper?.toc_status === "processing") {
    return Math.min(99, Math.max(8, Number(paper.toc_progress) || 8));
  }
  if (paper?.toc_status === "succeeded") return 100;
  return Number(paper?.toc_progress) || 0;
}

function collectLibraryDocuments(folders = folderList.value, unassigned = unassignedDocs.value) {
  const documents = [...(unassigned || [])];
  const visit = (items) => {
    for (const folder of items || []) {
      documents.push(...(folder.documents || []));
      visit(folder.subfolders);
    }
  };
  visit(folders);
  return documents;
}

function stopLibraryTocPolling() {
  if (libraryTocPollTimer) {
    clearInterval(libraryTocPollTimer);
    libraryTocPollTimer = null;
  }
}

function syncLibraryTocPolling() {
  const active = collectLibraryDocuments().some(isTocInProgress);
  if (!active) {
    stopLibraryTocPolling();
    return;
  }
  if (libraryTocPollTimer) return;
  libraryTocPollTimer = setInterval(async () => {
    await fetchPastPapers();
    if (!collectLibraryDocuments().some(isTocInProgress)) {
      stopLibraryTocPolling();
    }
  }, 1000);
}

function stopUploadTocPolling() {
  if (uploadTocPollTimer) {
    clearInterval(uploadTocPollTimer);
    uploadTocPollTimer = null;
  }
}

function finishUploadOverlay() {
  stopUploadTocPolling();
  isUploading.value = false;
  uploadPhase.value = "uploading";
  tocUploadJobs.value = [];
  tocStallWarning.value = "";
  syncLibraryTocPolling();
}

function continueUploadInBackground() {
  finishUploadOverlay();
}

async function refreshTocUploadJobs() {
  const jobs = await Promise.all(
    tocUploadJobs.value.map(async (job) => {
      try {
        return await $fetch(`${apiBaseURL}/documents/${job.id}/table-of-contents/`);
      } catch {
        return job;
      }
    }),
  );
  tocUploadJobs.value = jobs;
  if (jobs.every((job) => !isTocInProgress(job))) {
    await fetchPastPapers();
    finishUploadOverlay();
    return;
  }
  if (jobs.every((job) => job.toc_status === "queued") && Date.now() - tocWaitStartedAt > 20000) {
    tocStallWarning.value =
      "Still waiting for the background worker. You can continue in the library; progress will keep updating.";
  }
}

function startUploadTocPolling() {
  stopUploadTocPolling();
  uploadTocPollTimer = setInterval(refreshTocUploadJobs, 1000);
  refreshTocUploadJobs();
}

const tocUploadOverallProgress = computed(() => {
  if (!tocUploadJobs.value.length) return 0;
  const total = tocUploadJobs.value.reduce(
    (sum, job) => sum + tocProgressForPaper(job),
    0,
  );
  return Math.round(total / tocUploadJobs.value.length);
});

const tocUploadStatusLabel = computed(() => {
  const firstMessage = tocUploadJobs.value.find((job) => job.toc_progress_message)?.toc_progress_message;
  if (firstMessage) return firstMessage;
  return "Reading the PDF outline and scanning printed contents pages.";
});

function promptDeletePaper(paper) {
  papersToDelete.value = [paper];
  showDeleteModal.value = true;
}

function promptDeleteSelected() {
  papersToDelete.value = [...selectedPapers.value];
  showDeleteModal.value = papersToDelete.value.length > 0;
}

function closeDeleteModal() {
  showDeleteModal.value = false;
  papersToDelete.value = [];
}

// Handles deleting one or more papers
async function deletePaper() {
  const papers = [...papersToDelete.value];
  if (!papers.length || isBulkActionRunning.value) return;

  isBulkActionRunning.value = true;
  try {
    const results = await Promise.allSettled(
      papers.map((paper) =>
        $fetch(`${apiBaseURL}/documents/${paper.id}/`, { method: "DELETE" }),
      ),
    );

    const failedPapers = [];
    results.forEach((result, index) => {
      if (result.status === "fulfilled") {
        selectedPaperIds.delete(papers[index].id);
      } else {
        failedPapers.push(papers[index]);
      }
    });

    closeDeleteModal();
    await fetchPastPapers();

    if (failedPapers.length) {
      console.error("Error deleting papers:", failedPapers);
      alert(
        `${failedPapers.length} paper${failedPapers.length === 1 ? "" : "s"} could not be deleted.`,
      );
    }
  } catch (error) {
    console.error("Error deleting papers:", error);
    alert("Delete Failed.");
    closeDeleteModal();
  } finally {
    isBulkActionRunning.value = false;
  }
}

// Handles initializing rename state
function initializeRename(paper) {
  paperToRename.value = paper;
  newPaperTitle.value = paper.title || "";
}

function cancelRename() {
  paperToRename.value = null;
  newPaperTitle.value = "";
}

async function confirmRename() {
  if (!paperToRename.value || newPaperTitle.value.trim() === "") {
    cancelRename();
    return;
  }

  const id = paperToRename.value.id;

  try {
    await $fetch(`${apiBaseURL}/documents/${id}/`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
      },
      body: { title: newPaperTitle.value.trim() },
    });

    await fetchPastPapers();
    cancelRename();
  } catch (error) {
    console.error("Error renaming paper:", error);
    alert("Rename Failed.");
    cancelRename();
  }
}

function isUpdatingReadStatus(documentId) {
  return updatingReadDocumentIds.has(documentId);
}

async function setDocumentRead(paper, event) {
  const isRead = event.target.checked;
  const previousValue = Boolean(paper.is_read);

  paper.is_read = isRead;
  updatingReadDocumentIds.add(paper.id);

  try {
    await $fetch(`${apiBaseURL}/documents/${paper.id}/`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
      },
      body: { is_read: isRead },
    });
  } catch (error) {
    paper.is_read = previousValue;
    event.target.checked = previousValue;
    console.error("Error updating read status:", error);
    alert("Read Status Update Failed.");
  } finally {
    updatingReadDocumentIds.delete(paper.id);
  }
}

function togglePaperSelection(paperId, event) {
  if (event.target.checked) {
    selectedPaperIds.add(paperId);
  } else {
    selectedPaperIds.delete(paperId);
  }
}

function toggleAllFilteredPapers(event) {
  for (const paper of filteredPapers.value) {
    if (event.target.checked) {
      selectedPaperIds.add(paper.id);
    } else {
      selectedPaperIds.delete(paper.id);
    }
  }
}

async function setSelectedDocumentsRead(isRead) {
  const papers = [...selectedPapers.value];
  if (!papers.length || isBulkActionRunning.value) return;

  isBulkActionRunning.value = true;
  const previousValues = new Map(
    papers.map((paper) => [paper.id, Boolean(paper.is_read)]),
  );

  for (const paper of papers) {
    paper.is_read = isRead;
    updatingReadDocumentIds.add(paper.id);
  }

  const results = await Promise.allSettled(
    papers.map((paper) =>
      $fetch(`${apiBaseURL}/documents/${paper.id}/`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: { is_read: isRead },
      }),
    ),
  );

  let failedCount = 0;
  results.forEach((result, index) => {
    const paper = papers[index];
    if (result.status === "rejected") {
      paper.is_read = previousValues.get(paper.id);
      failedCount += 1;
    }
    updatingReadDocumentIds.delete(paper.id);
  });

  isBulkActionRunning.value = false;
  if (failedCount) {
    alert(
      `Read status could not be updated for ${failedCount} paper${failedCount === 1 ? "" : "s"}.`,
    );
  }
}

// Update the folder for a document
async function updateDocumentFolder(paper, newFolderId) {
  const paperId = paper.id;

  try {
    await $fetch(`${apiBaseURL}/documents/${paperId}/`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
      },
      body: { folder: newFolderId },
    });

    await fetchPastPapers();
  } catch (error) {
    console.error("Error updating document folder:", error);
    alert("Update Failed.");
  }
}

// Update the folder for a note
async function updateNoteFolder(note, newFolderId) {
  try {
    await $fetch(`${apiBaseURL}/notes/${note.id}/`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
      },
      body: { folder: newFolderId },
    });

    await fetchPastPapers();
  } catch (error) {
    console.error("Error updating note folder:", error);
    alert("Update Failed.");
  }
}

// NOTE HANDLING FUNCS

function navigateToNote(noteId) {
  navigateTo(`/notes/${noteId}`);
}

// Opens the creation modal with `folderId` preselected, mirroring how the
// upload modal files a paper into a folder.
function openNewNoteModal(folderId = null) {
  closeMenus();
  newNoteFolderId.value = folderId;
  showNewNote.value = true;
}

async function onNoteCreated(note) {
  await navigateTo(`/notes/${note.id}`);
}

async function onNotesImported() {
  await fetchPastPapers();
}

function notePreview(content) {
  return (
    String(content || "")
      .replace(/[#>*_\[\]-]/g, " ")
      .replace(/\s+/g, " ")
      .trim() || "Empty note"
  );
}

async function deleteNoteFromLibrary(note) {
  if (!confirm(`Delete "${note.title}"? This cannot be undone.`)) return;
  try {
    await $fetch(`${apiBaseURL}/notes/${note.id}/`, { method: "DELETE" });
    await fetchPastPapers();
  } catch (error) {
    console.error("Error deleting note:", error);
    alert("Delete Failed.");
  }
}

// FOLDER HANDLING FUNCS

// Opening dropdown when folder is activated
function activateFolder(folderId) {
  activeFolderId.value = folderId;

  if (folderId !== null && !expandedFolderIds.value.includes(folderId)) {
    toggleFolderExpanded(folderId);
  }

  expandFolderAncestors(folderId);

  localStorage.setItem(
    "researchMarker_lastFolder",
    folderId === null ? "unassigned" : folderId,
  );
}

// Create a new folder
function startCreatingFolder() {
  isCreatingFolder.value = true;
  newFolderName.value = "";
}

function cancelCreatingFolder() {
  isCreatingFolder.value = false;
  newFolderName.value = "";
}

async function finishCreatingFolder() {
  if (!isCreatingFolder.value) return;

  const name = newFolderName.value.trim();
  if (name === "") {
    cancelCreatingFolder();
    return;
  }

  try {
    await $fetch(`${apiBaseURL}/folders/`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: { name: name, parent: null },
    });
    await fetchPastPapers();
  } catch (error) {
    if (error.response && error.response.status === 400) {
      alert("You can't have two folders of the same name at this level.");
    } else {
      console.error("Error creating folder:", error);
      alert("Folder Creation Failed.");
    }
  } finally {
    cancelCreatingFolder();
  }
}

function startCreatingSubfolder(parentId) {
  closeMenus();
  creatingSubfolderParentId.value = parentId;
  newSubfolderName.value = "";
  if (!expandedFolderIds.value.includes(parentId)) {
    expandedFolderIds.value.push(parentId);
  }
}

function cancelCreatingSubfolder() {
  creatingSubfolderParentId.value = null;
  newSubfolderName.value = "";
}

async function finishCreatingSubfolder() {
  if (creatingSubfolderParentId.value === null) return;

  const name = newSubfolderName.value.trim();
  const parentId = creatingSubfolderParentId.value;

  if (name === "") {
    cancelCreatingSubfolder();
    return;
  }

  try {
    await $fetch(`${apiBaseURL}/folders/`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: { name, parent: parentId },
    });
    await fetchPastPapers();
    expandFolderAncestors(parentId);
  } catch (error) {
    if (error.response && error.response.status === 400) {
      alert("You can't have two folders of the same name at this level.");
    } else {
      console.error("Error creating subfolder:", error);
      alert("Subfolder Creation Failed.");
    }
  } finally {
    cancelCreatingSubfolder();
  }
}

// Rename an existing folder
function startRenamingFolder(folder) {
  closeMenus();
  renamingFolderId.value = folder.id;
  renamingFolderTitle.value = folder.name;
}

function cancelRenamingFolder() {
  renamingFolderId.value = null;
  renamingFolderTitle.value = "";
}

async function finishRenamingFolder() {
  if (renamingFolderId.value === null) return;

  const name = renamingFolderTitle.value.trim();
  const id = renamingFolderId.value;

  if (name === "") {
    cancelRenamingFolder();
    return;
  }

  try {
    await $fetch(`${apiBaseURL}/folders/${id}/`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
      },
      body: { name: name },
    });
    await fetchPastPapers();
  } catch (error) {
    if (error.response && error.response.status === 400) {
      alert("You can't have two folders of the same name at this level.");
    } else {
      console.error("Error renaming folder:", error);
      alert("Folder Rename Failed.");
    }
  } finally {
    cancelRenamingFolder();
  }
}

// Delete a folder
function promptDeleteFolder(folder) {
  closeMenus();
  folderToDelete.value = folder;
  showDeleteFolderModal.value = true;
}

async function confirmDeleteFolder() {
  if (!folderToDelete.value) return;
  const id = folderToDelete.value.id;

  try {
    await $fetch(`${apiBaseURL}/folders/${id}/`, {
      method: "DELETE",
    });

    if (activeFolderId.value === id) {
      activeFolderId.value = null;
    }
    await fetchPastPapers();
  } catch (error) {
    console.error("Error deleting folder:", error);
    alert("Folder Deletion Failed.");
  } finally {
    showDeleteFolderModal.value = false;
    folderToDelete.value = null;
  }
}

function toggleFolderMenu(folderId) {
  if (activeMenuFolderId.value === folderId) {
    activeMenuFolderId.value = null;
  } else {
    activeMenuFolderId.value = folderId;
  }
}

function closeMenus() {
  activeMenuFolderId.value = null;
}

function toggleFolderExpanded(folderId) {
  if (expandedFolderIds.value.includes(folderId)) {
    expandedFolderIds.value = expandedFolderIds.value.filter(
      (id) => id !== folderId,
    );
  } else {
    expandedFolderIds.value.push(folderId);
  }
}

// Computed properties

// Combines folders with unassigned documents into a single list
const allFolders = computed(() => {
  const folders = [...folderList.value];
  folders.push({
    id: null,
    name: "Unassigned",
    documents: unassignedDocs.value,
    subfolders: [],
  });
  return folders;
});

// Docs for current folder
const currentDocuments = computed(() => {
  if (activeFolderId.value === null) {
    return unassignedDocs.value;
  }
  const folder = findFolderById(folderList.value, activeFolderId.value);
  return folder ? folder.documents : [];
});

// Notes for current folder, same lookup as currentDocuments
const currentNotes = computed(() => {
  if (activeFolderId.value === null) {
    return unassignedNotes.value;
  }
  const folder = findFolderById(folderList.value, activeFolderId.value);
  return folder ? folder.notes || [] : [];
});

// Cgecks if there are any papers to show
const hasPapers = computed(() => {
  return currentDocuments.value.length > 0;
});

const hasNotes = computed(() => {
  return currentNotes.value.length > 0;
});

// Filters and sorts notes based on the same search box/sort select as papers
const filteredNotes = computed(() => {
  let list = [...currentNotes.value];

  if (sortBy.value === "custom") {
    list.sort(
      (a, b) =>
        (a.sort_order ?? 0) - (b.sort_order ?? 0) || (a.id ?? 0) - (b.id ?? 0),
    );
  } else if (sortBy.value === "newest") {
    list.sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
  } else if (sortBy.value === "oldest") {
    list.sort((a, b) => new Date(a.created_at) - new Date(b.created_at));
  } else if (sortBy.value === "title") {
    list.sort((a, b) =>
      (a.title || "").localeCompare(b.title || "", undefined, {
        sensitivity: "base",
      }),
    );
  }

  if (searchQuery.value.trim()) {
    const q = searchQuery.value.toLowerCase();
    list = list.filter((note) =>
      `${note.title} ${note.content}`.toLowerCase().includes(q),
    );
  }

  return list;
});

// Filters and sorts papers based on user input
const filteredPapers = computed(() => {
  let list = [...currentDocuments.value];

  if (sortBy.value === "custom") {
    list.sort(
      (a, b) =>
        (a.sort_order ?? 0) - (b.sort_order ?? 0) || (a.id ?? 0) - (b.id ?? 0),
    );
  } else if (sortBy.value === "newest") {
    list.sort((a, b) => new Date(b.uploaded_at) - new Date(a.uploaded_at));
  } else if (sortBy.value === "oldest") {
    list.sort((a, b) => new Date(a.uploaded_at) - new Date(b.uploaded_at));
  } else if (sortBy.value === "title") {
    list.sort((a, b) =>
      (a.title || "").localeCompare(b.title || "", undefined, {
        sensitivity: "base",
      }),
    );
  }

  if (searchQuery.value.trim()) {
    const q = searchQuery.value.toLowerCase();
    list = list.filter((paper) =>
      (paper.title || "").toLowerCase().includes(q),
    );
  }

  return list;
});

const selectedPapers = computed(() =>
  currentDocuments.value.filter((paper) => selectedPaperIds.has(paper.id)),
);

const selectedPaperCount = computed(() => selectedPapers.value.length);

const allFilteredPapersSelected = computed(
  () =>
    filteredPapers.value.length > 0 &&
    filteredPapers.value.every((paper) => selectedPaperIds.has(paper.id)),
);

const someFilteredPapersSelected = computed(
  () =>
    !allFilteredPapersSelected.value &&
    filteredPapers.value.some((paper) => selectedPaperIds.has(paper.id)),
);

watch(activeFolderId, () => {
  selectedPaperIds.clear();
  closeDeleteModal();
});

function formatDate(isoString) {
  if (!isoString) return "—";

  const date = new Date(isoString);

  if (isNaN(date.getTime())) return isoString;

  return date.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    timeZone: "UTC",
  });
}

// Annotate Page Navigation
// ADD PAGE NUM LOGIC HERE, IT SHOULD BE A QUERY PARAM
function navigateToAnnotate(paperId, lastPage, zoom) {
  navigateTo({
    path: `/annotate/${paperId}`,
    query: {
      page: lastPage,
      zoom: zoom,
    },
  });
}

const folderTreeState = reactive({
  activeFolderId,
  expandedFolderIds,
  renamingFolderId,
  renamingFolderTitle,
  activeMenuFolderId,
  activeDropFolderId,
  creatingSubfolderParentId,
  newSubfolderName,
  dragOverDoc,
});

provide("colorScheme", colorScheme);
provide("folderTreeState", folderTreeState);
provide("folderActions", {
  activateFolder,
  toggleFolderExpanded,
  toggleFolderMenu,
  startRenamingFolder,
  finishRenamingFolder,
  cancelRenamingFolder,
  startCreatingSubfolder,
  finishCreatingSubfolder,
  cancelCreatingSubfolder,
  promptDeleteFolder,
  onDragStart,
  onDragOverDocument,
  onDragLeaveDocument,
  onDropOnDocument,
  onDropOnFolder: onDrop,
  setActiveDropFolderId: (folderId) => {
    activeDropFolderId.value = folderId;
  },
  clearActiveDropFolderId: () => {
    activeDropFolderId.value = null;
  },
  navigateToAnnotate,
  setDocumentRead,
  isUpdatingReadStatus,
  navigateToNote,
  openNewNoteModal,
});
</script>

<style scoped>
.folder-tree-scroll {
  /* Place the native scrollbar on the left. */
  direction: rtl;
  scrollbar-color: #475569 transparent;
  scrollbar-gutter: stable;
  scrollbar-width: thin;
}

.folder-tree-scroll > * {
  direction: ltr;
}

.bulk-actions-enter-active,
.bulk-actions-leave-active {
  transition: opacity 150ms ease, transform 150ms ease;
}

.bulk-actions-enter-from,
.bulk-actions-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}
</style>
