(() => {
    "use strict";

    const state = {
        currentMonth: Number(document.body.dataset.currentMonth || new Date().getMonth() + 1),
        seasonalIngredients: [],
        activeIngredient: "",
        cookingExcludeIds: new Set(),
        currentRecipeIds: [],
        currentSlots: new Map(),
        recipeCache: new Map(),
        selectedRecipeIds: new Set(),
        takeoutExcludeIds: new Set(),
        currentTakeoutId: null,
        lastTakeoutResponse: null,
        places: [],
        cookingLoading: false,
        takeoutLoading: false,
    };

    const $ = (selector, root = document) => root.querySelector(selector);
    const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

    const elements = {
        tabCooking: $("#tab-cooking"),
        tabTakeout: $("#tab-takeout"),
        panelCooking: $("#panel-cooking"),
        panelTakeout: $("#panel-takeout"),
        seasonalList: $("#seasonal-list"),
        seasonalSummary: $("#seasonal-summary"),
        activeIngredientLabel: $("#active-ingredient-label"),
        cookingMode: $("#cooking-mode"),
        cookingMaxMinutes: $("#cooking-max-minutes"),
        preferSeasonal: $("#prefer-seasonal"),
        cookingBlindBox: $("#cooking-blind-box"),
        cookingRefresh: $("#cooking-refresh"),
        cookingContext: $("#cooking-context"),
        cookingMessage: $("#cooking-message"),
        recipeLoading: $("#recipe-loading"),
        recipeGrid: $("#recipe-grid"),
        selectedRecipeCount: $("#selected-recipe-count"),
        shoppingListButton: $("#shopping-list-button"),
        shoppingDialog: $("#shopping-dialog"),
        closeShoppingDialog: $("#close-shopping-dialog"),
        shoppingListContent: $("#shopping-list-content"),
        takeoutPrice: $("#takeout-price-level"),
        takeoutVibe: $("#takeout-vibe-tag"),
        takeoutBlindBox: $("#takeout-blind-box"),
        takeoutRecommendation: $("#takeout-recommendation"),
        addPlaceForm: $("#add-place-form"),
        placeShopName: $("#place-shop-name"),
        placeSignature: $("#place-signature"),
        placePrice: $("#place-price"),
        placeVibe: $("#place-vibe"),
        placeNote: $("#place-note"),
        placeIsAvoid: $("#place-is-avoid"),
        placesCount: $("#places-count"),
        placesList: $("#places-list"),
        toastRegion: $("#toast-region"),
    };

    function escapeHtml(value) {
        return String(value ?? "").replace(/[&<>"']/g, (character) => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#039;",
        })[character]);
    }

    function formatApiError(payload) {
        if (!payload) {
            return "请求失败，请稍后重试。";
        }
        if (typeof payload.detail === "string") {
            return payload.detail;
        }
        if (Array.isArray(payload.detail)) {
            return payload.detail.map((item) => item.msg || "请求参数有误").join("；");
        }
        return payload.message || "请求失败，请稍后重试。";
    }

    async function apiFetch(path, options = {}) {
        const requestOptions = { ...options };
        if (requestOptions.body && !requestOptions.headers) {
            requestOptions.headers = { "Content-Type": "application/json" };
        }
        const response = await fetch(path, requestOptions);
        const raw = await response.text();
        let payload = null;
        if (raw) {
            try {
                payload = JSON.parse(raw);
            } catch {
                payload = null;
            }
        }
        if (!response.ok) {
            throw new Error(formatApiError(payload));
        }
        return payload;
    }

    function showToast(message, tone = "success") {
        const toast = document.createElement("div");
        const toneClass = tone === "error"
            ? "border-[#eab5aa] text-[#813e33]"
            : "border-[#bdcbb5] text-[#385039]";
        toast.className = `toast pointer-events-auto w-full rounded-xl border bg-[#fffdf8] px-4 py-3 text-center text-sm font-bold shadow-xl ${toneClass}`;
        toast.textContent = message;
        elements.toastRegion.appendChild(toast);
        window.setTimeout(() => {
            toast.style.opacity = "0";
            toast.style.transform = "translateY(6px)";
            toast.style.transition = "opacity .2s ease, transform .2s ease";
            window.setTimeout(() => toast.remove(), 220);
        }, 2800);
    }

    function setButtonBusy(button, busy, label = "正在决定") {
        if (!button) {
            return;
        }
        if (busy && !button.dataset.idleHtml) {
            button.dataset.idleHtml = button.innerHTML;
        }
        button.disabled = busy;
        if (busy) {
            button.innerHTML = `<span class="inline-flex items-center gap-2"><span class="h-4 w-4 animate-spin rounded-full border-2 border-current border-r-transparent"></span>${escapeHtml(label)}</span>`;
        } else if (button.dataset.idleHtml) {
            button.innerHTML = button.dataset.idleHtml;
            delete button.dataset.idleHtml;
        }
    }

    function activateTab(mode, focusButton = false) {
        const isCooking = mode === "cooking";
        elements.tabCooking.setAttribute("aria-selected", String(isCooking));
        elements.tabTakeout.setAttribute("aria-selected", String(!isCooking));
        elements.panelCooking.classList.toggle("hidden", !isCooking);
        elements.panelTakeout.classList.toggle("hidden", isCooking);
        if (focusButton) {
            (isCooking ? elements.tabCooking : elements.tabTakeout).focus();
        }
    }

    function updateDisplayDate() {
        const now = new Date();
        const label = $("#site-date-label");
        if (label) {
            label.textContent = `${now.getFullYear()} · ${now.getMonth() + 1} 月`;
        }
    }

    function renderSeasonalIngredients() {
        if (!state.seasonalIngredients.length) {
            elements.seasonalList.innerHTML = '<span class="season-chip rounded-full px-3 py-2 text-xs font-semibold">这个月的当季食材还在路上</span>';
            elements.seasonalSummary.textContent = "暂时没有匹配到当季食材";
            return;
        }

        elements.seasonalList.innerHTML = state.seasonalIngredients.map((item) => `
            <button
                class="season-chip rounded-full px-3 py-2 text-xs font-semibold"
                type="button"
                data-ingredient="${escapeHtml(item.name)}"
                aria-pressed="${state.activeIngredient === item.name}"
                title="${escapeHtml(item.tip)}"
            >
                ${escapeHtml(item.name)}
                <span class="ml-1 opacity-60">· ${escapeHtml(item.category)}</span>
            </button>
        `).join("");

        const regions = new Set(state.seasonalIngredients.map((item) => item.region));
        elements.seasonalSummary.textContent = `${state.currentMonth} 月有 ${state.seasonalIngredients.length} 种灵感食材，覆盖 ${regions.size} 个地区标签`;
        elements.activeIngredientLabel.classList.toggle("hidden", !state.activeIngredient);
        elements.activeIngredientLabel.textContent = state.activeIngredient ? `正在看 ${state.activeIngredient}` : "";
    }

    async function loadSeasonalIngredients() {
        try {
            const data = await apiFetch(`/api/cooking/seasonal?month=${state.currentMonth}`);
            state.seasonalIngredients = data;
            renderSeasonalIngredients();
        } catch (error) {
            elements.seasonalList.innerHTML = `<span class="season-chip rounded-full px-3 py-2 text-xs font-semibold">${escapeHtml(error.message)}</span>`;
            elements.seasonalSummary.textContent = "加载失败，菜谱推荐仍可使用";
        }
    }

    function updateCookingContext() {
        const maxMinutes = elements.cookingMaxMinutes.value;
        const modeLabels = {
            balanced: "1素菜 + 1荤菜 + 1随机",
            soup_combo: "1荤菜 + 1素菜 + 1汤",
            quick: "15分钟快手",
            seasonal_first: "当季优先",
        };
        const details = [modeLabels[elements.cookingMode.value]];
        if (state.activeIngredient) {
            details.push(`含「${state.activeIngredient}」`);
        }
        if (maxMinutes) {
            details.push(`${maxMinutes} 分钟内`);
        }
        if (elements.preferSeasonal.checked && elements.cookingMode.value !== "seasonal_first") {
            details.push("当季食材优先");
        }
        elements.cookingContext.textContent = details.length
            ? `当前条件：${details.join(" · ")}，固定按槽位搭配 3 道。`
            : "不限耗时，最多展示 3 道随手就能做的菜。";
    }

    function recipeCardTemplate(recipe) {
        const selected = state.selectedRecipeIds.has(recipe.id);
        const slot = state.currentSlots.get(recipe.id);
        const slotRole = slot?.role || recipe.meal_type;
        const fallbackTag = slot?.is_fallback
            ? '<span class="tag tag-warm">条件降级补位</span>'
            : "";
        const fallbackNote = slot?.fallback_reason
            ? `<p class="mt-3 rounded-xl bg-[#fff5e9] px-3 py-2 text-[11px] leading-5 text-[#8b5a3c]">${escapeHtml(slot.fallback_reason)}</p>`
            : "";
        const seasonalTags = recipe.seasonal_matches.map((name) => `
            <span class="tag tag-leaf">当季 · ${escapeHtml(name)}</span>
        `).join("");
        const seasonTags = recipe.season_tags.map((tag) => `
            <span class="tag tag-neutral">${escapeHtml(tag)}</span>
        `).join("");
        const ingredients = recipe.ingredients.map((ingredient) => `
            <span class="rounded-lg border border-[#ebe4d7] bg-[#faf7f0] px-2.5 py-1.5 text-xs text-[#60655a]">
                ${escapeHtml(ingredient.name)}
                <span class="ml-1 text-[#96978d]">${escapeHtml(ingredient.amount)}</span>
            </span>
        `).join("");
        const steps = recipe.steps.map((step) => `<li class="pl-1">${escapeHtml(step)}</li>`).join("");

        return `
            <article class="recipe-card paper-card flex h-full flex-col rounded-[1.5rem] p-5 ${selected ? "is-selected" : ""}" data-recipe-card="${recipe.id}" data-slot-role="${escapeHtml(slotRole)}">
                <div class="flex items-start justify-between gap-3">
                    <div class="flex flex-wrap gap-1.5">
                        <span class="tag tag-role">槽位 · ${escapeHtml(slotRole)}</span>
                        <span class="tag tag-neutral">${escapeHtml(recipe.meal_type)}</span>
                        ${fallbackTag}
                        ${seasonalTags || seasonTags}
                    </div>
                    <label class="flex cursor-pointer items-center gap-2 rounded-full bg-[#f5f1e9] px-2.5 py-1.5 text-xs font-bold text-[#5e6458]" title="勾选后可合并买菜">
                        <input class="recipe-check" type="checkbox" data-recipe-id="${recipe.id}" ${selected ? "checked" : ""} aria-label="选择${escapeHtml(recipe.title)}">
                        加入
                    </label>
                </div>
                <h3 class="mt-4 font-serif text-2xl font-black leading-tight text-[#30382c]">${escapeHtml(recipe.title)}</h3>
                ${fallbackNote}
                <div class="mt-3 flex items-center gap-4 text-xs font-semibold text-[#767a70]">
                    <span>⏱ ${recipe.cook_minutes} 分钟</span>
                    <span>👥 ${recipe.servings} 人份</span>
                </div>
                <div class="mt-4 flex flex-wrap gap-1.5">${ingredients}</div>
                <details class="group mt-4 rounded-xl border border-[#ece6da] bg-[#fbf8f1]">
                    <summary class="flex cursor-pointer list-none items-center justify-between px-3.5 py-3 text-xs font-extrabold text-[#566151]">
                        查看做法
                        <span class="transition group-open:rotate-180">⌄</span>
                    </summary>
                    <ol class="list-decimal space-y-2 border-t border-[#eee8dd] px-7 py-3 text-xs leading-6 text-[#686c62]">${steps}</ol>
                </details>
                <div class="mt-auto flex flex-wrap gap-1.5 pt-4">${seasonalTags ? seasonTags : ""}</div>
            </article>
        `;
    }

    function renderRecipes(recipes) {
        if (!recipes.length) {
            elements.recipeGrid.innerHTML = `
                <div class="paper-card col-span-full rounded-[1.5rem] px-6 py-12 text-center">
                    <div class="text-3xl" aria-hidden="true">🥬</div>
                    <h3 class="mt-3 font-serif text-xl font-black text-[#3e4939]">这组条件有点太严格</h3>
                    <p class="mt-2 text-sm text-[#7a7c72]">试试放宽耗时，或取消当季食材筛选。</p>
                </div>
            `;
            return;
        }

        elements.recipeGrid.innerHTML = recipes.map(recipeCardTemplate).join("");
    }

    function setCookingLoading(isLoading) {
        state.cookingLoading = isLoading;
        elements.recipeLoading.classList.toggle("hidden", !isLoading);
        elements.recipeGrid.classList.toggle("opacity-40", isLoading);
        elements.cookingBlindBox.disabled = isLoading;
        elements.cookingRefresh.disabled = isLoading;
        elements.cookingMode.disabled = isLoading;
        elements.cookingMaxMinutes.disabled = isLoading;
        elements.preferSeasonal.disabled = isLoading;
    }

    async function loadRecipes({ addCurrentToExclude = false } = {}) {
        if (state.cookingLoading) {
            return;
        }
        if (addCurrentToExclude) {
            state.currentRecipeIds.forEach((recipeId) => state.cookingExcludeIds.add(recipeId));
        }

        const parameters = new URLSearchParams({
            month: String(state.currentMonth),
            mode: elements.cookingMode.value,
            prefer_seasonal: String(elements.preferSeasonal.checked),
        });
        if (elements.cookingMaxMinutes.value) {
            parameters.set("max_minutes", elements.cookingMaxMinutes.value);
        }
        if (state.cookingExcludeIds.size) {
            parameters.set("exclude_ids", Array.from(state.cookingExcludeIds).join(","));
        }
        if (state.activeIngredient) {
            parameters.set("ingredient", state.activeIngredient);
        }

        setCookingLoading(true);
        try {
            const data = await apiFetch(`/api/cooking/recommend?${parameters.toString()}`);
            if (data.exclusions_reset) {
                state.cookingExcludeIds.clear();
            }
            state.currentRecipeIds = data.recipes.map((recipe) => recipe.id);
            state.currentSlots = new Map(
                data.slots.map((slot) => [slot.recipe_id, slot]),
            );
            data.recipes.forEach((recipe) => state.recipeCache.set(recipe.id, recipe));
            elements.cookingMessage.textContent = data.message;
            renderRecipes(data.recipes);
            updateSelectedRecipeCount();
        } catch (error) {
            elements.cookingMessage.textContent = error.message;
            elements.recipeGrid.innerHTML = `
                <div class="paper-card col-span-full rounded-[1.5rem] px-6 py-10 text-center text-sm font-semibold text-[#874c3f]">
                    菜谱加载失败，请稍后重试。
                </div>
            `;
            showToast(error.message, "error");
        } finally {
            setCookingLoading(false);
        }
    }

    function updateSelectedRecipeCount() {
        const count = state.selectedRecipeIds.size;
        elements.selectedRecipeCount.textContent = count
            ? `已选 ${count} 道菜，将自动合并重复食材`
            : "还没有选择菜谱";
        elements.shoppingListButton.disabled = count === 0;
        elements.shoppingListButton.textContent = count
            ? `生成合并买菜清单（${count}）`
            : "生成合并买菜清单";
    }

    function renderShoppingList(data) {
        const rows = data.items.map((item) => `
            <li class="flex items-start justify-between gap-4 border-b border-[#eee8dc] py-3 last:border-0">
                <div>
                    <p class="text-sm font-extrabold text-[#3d4739]">${escapeHtml(item.name)}</p>
                    <p class="mt-1 text-[11px] leading-5 text-[#93948a]">${item.recipe_names.map(escapeHtml).join(" · ")}</p>
                </div>
                <span class="shrink-0 rounded-lg bg-[#eef2e9] px-2.5 py-1 text-xs font-bold text-[#4f684b]">${escapeHtml(item.amount)}</span>
            </li>
        `).join("");

        elements.shoppingListContent.innerHTML = `
            <div class="rounded-2xl bg-[#f7f1e3] p-4">
                <p class="text-sm leading-6 text-[#5f6258]">
                    为 <strong>${escapeHtml(data.recipe_titles.join("、"))}</strong> 准备了
                    <strong>${data.total_distinct}</strong> 样食材。
                </p>
            </div>
            <ul class="mt-3">${rows}</ul>
            <p class="mt-4 text-xs leading-5 text-[#8d8e84]">同名食材已合并；相同计量单位会自动相加，不同单位会并列保留，方便你按家里的实际包装调整。</p>
        `;
    }

    async function openShoppingList() {
        if (!state.selectedRecipeIds.size) {
            showToast("先勾选至少一道菜", "error");
            return;
        }
        setButtonBusy(elements.shoppingListButton, true);
        try {
            const data = await apiFetch("/api/cooking/shopping-list", {
                method: "POST",
                body: JSON.stringify({ recipe_ids: Array.from(state.selectedRecipeIds) }),
            });
            renderShoppingList(data);
            if (typeof elements.shoppingDialog.showModal === "function") {
                elements.shoppingDialog.showModal();
            } else {
                elements.shoppingDialog.setAttribute("open", "");
            }
        } catch (error) {
            showToast(error.message, "error");
        } finally {
            setButtonBusy(elements.shoppingListButton, false);
        }
    }

    function renderTakeoutLoading() {
        elements.takeoutRecommendation.innerHTML = `
            <div class="paper-card rounded-[1.5rem] p-5">
                <div class="skeleton h-5 w-28 rounded-full"></div>
                <div class="skeleton mt-6 h-9 w-2/3 rounded-lg"></div>
                <div class="skeleton mt-4 h-4 w-full rounded"></div>
                <div class="skeleton mt-2 h-4 w-5/6 rounded"></div>
                <div class="skeleton mt-7 h-12 w-40 rounded-xl"></div>
            </div>
        `;
    }

    function renderTakeoutRecommendation(data) {
        state.lastTakeoutResponse = data;
        const place = data.recommendation;
        if (!place) {
            elements.takeoutRecommendation.innerHTML = `
                <div class="paper-card rounded-[1.5rem] px-6 py-12 text-center">
                    <div class="text-3xl" aria-hidden="true">🛵</div>
                    <h3 class="mt-3 font-serif text-xl font-black text-[#3e4939]">今天的外卖池空了</h3>
                    <p class="mt-2 text-sm text-[#7a7c72]">${escapeHtml(data.message)}</p>
                </div>
            `;
            return;
        }

        state.currentTakeoutId = place.id;
        const history = place.last_ordered_at
            ? `上次吃：${formatDate(place.last_ordered_at)}`
            : "还没在记录里吃过";
        const relaxedBadge = data.cooldown_relaxed
            ? '<span class="tag tag-danger">已临时放宽冷却期</span>'
            : '<span class="tag tag-leaf">已避开冷却期</span>';

        elements.takeoutRecommendation.innerHTML = `
            <article class="paper-card relative overflow-hidden rounded-[1.75rem] p-5 sm:p-7">
                <div class="pointer-events-none absolute -right-12 -top-12 h-40 w-40 rounded-full bg-[#f3d7c4]/55 blur-2xl"></div>
                <div class="relative">
                    <div class="flex flex-wrap items-center gap-2">
                        <span class="tag tag-warm">${escapeHtml(place.price_level)}</span>
                        <span class="tag tag-leaf">${escapeHtml(place.vibe_tag)}</span>
                        ${relaxedBadge}
                    </div>
                    <h3 class="mt-5 font-serif text-3xl font-black leading-tight text-[#2e382a] sm:text-4xl">${escapeHtml(place.shop_name)}</h3>
                    <p class="mt-2 text-base font-extrabold text-[#9b573f]">必点：${escapeHtml(place.signature_dish)}</p>
                    <div class="mt-5 rounded-2xl bg-[#f8f3e9] p-4">
                        <p class="text-sm font-bold leading-6 text-[#596054]">${escapeHtml(data.reason)}</p>
                        <p class="mt-2 text-xs leading-5 text-[#898b81]">${escapeHtml(history)}</p>
                    </div>
                    <div class="mt-4 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                        <p class="text-xs leading-5 text-[#777b70]">${escapeHtml(data.message)}</p>
                        <button class="primary-button shrink-0 rounded-xl px-5 py-3 text-sm font-extrabold" type="button" data-order-place-id="${place.id}">
                            就吃这家 · 记入今日已吃
                        </button>
                    </div>
                </div>
            </article>
        `;
    }

    async function drawTakeout({ addCurrentToExclude = true } = {}) {
        if (state.takeoutLoading) {
            return;
        }
        if (addCurrentToExclude && state.currentTakeoutId !== null) {
            state.takeoutExcludeIds.add(state.currentTakeoutId);
        }

        const parameters = new URLSearchParams({ cooldown_days: "5" });
        if (elements.takeoutPrice.value) {
            parameters.set("price_level", elements.takeoutPrice.value);
        }
        if (elements.takeoutVibe.value) {
            parameters.set("vibe_tag", elements.takeoutVibe.value);
        }
        if (state.takeoutExcludeIds.size) {
            parameters.set("exclude_ids", Array.from(state.takeoutExcludeIds).join(","));
        }

        state.takeoutLoading = true;
        elements.takeoutBlindBox.disabled = true;
        renderTakeoutLoading();
        try {
            const data = await apiFetch(`/api/takeout/recommend?${parameters.toString()}`);
            renderTakeoutRecommendation(data);
        } catch (error) {
            elements.takeoutRecommendation.innerHTML = `
                <div class="paper-card rounded-[1.5rem] px-6 py-10 text-center text-sm font-semibold text-[#874c3f]">
                    外卖盲盒暂时打不开，请稍后重试。
                </div>
            `;
            showToast(error.message, "error");
        } finally {
            state.takeoutLoading = false;
            elements.takeoutBlindBox.disabled = false;
        }
    }

    async function markOrdered(placeId, button) {
        setButtonBusy(button, true);
        try {
            const data = await apiFetch(`/api/takeout/places/${placeId}/ordered`, {
                method: "PATCH",
            });
            button.textContent = "今天已记下 ✓";
            button.disabled = true;
            button.dataset.idleHtml = "";
            showToast(data.message);
            await loadPlaces();
        } catch (error) {
            setButtonBusy(button, false);
            showToast(error.message, "error");
        }
    }

    function formatDate(value) {
        if (!value) {
            return "";
        }
        const parsed = new Date(`${value}T00:00:00`);
        if (Number.isNaN(parsed.getTime())) {
            return value;
        }
        return new Intl.DateTimeFormat("zh-CN", {
            month: "numeric",
            day: "numeric",
        }).format(parsed);
    }

    function daysSince(value) {
        if (!value) {
            return null;
        }
        const parsed = new Date(`${value}T00:00:00`);
        if (Number.isNaN(parsed.getTime())) {
            return null;
        }
        const today = new Date();
        today.setHours(0, 0, 0, 0);
        return Math.max(0, Math.floor((today.getTime() - parsed.getTime()) / 86400000));
    }

    function placeCardTemplate(place) {
        const elapsedDays = daysSince(place.last_ordered_at);
        const inCooldown = !place.is_avoid && elapsedDays !== null && elapsedDays < 5;
        const statusTags = [
            place.is_avoid
                ? '<span class="tag tag-danger">踩雷拉黑</span>'
                : '<span class="tag tag-leaf">常点选项</span>',
            inCooldown ? '<span class="tag tag-warm">冷却中</span>' : "",
        ].join("");
        const lastOrderedText = place.last_ordered_at
            ? `上次下单 ${formatDate(place.last_ordered_at)}${elapsedDays === 0 ? " · 就是今天" : ""}`
            : "还没记录下单";

        return `
            <article class="paper-card rounded-2xl p-4 ${place.is_avoid ? "border-[#ebc7bf] bg-[#fff9f6]" : ""}" data-place-card="${place.id}">
                <div class="flex items-start justify-between gap-3">
                    <div>
                        <div class="flex flex-wrap gap-1.5">${statusTags}</div>
                        <h3 class="mt-3 font-serif text-xl font-black text-[#343d30]">${escapeHtml(place.shop_name)}</h3>
                        <p class="mt-1 text-sm font-bold text-[#9a5b45]">${escapeHtml(place.signature_dish)}</p>
                    </div>
                    <div class="text-right text-xs font-semibold text-[#7e8176]">
                        <p>${escapeHtml(place.price_level)}</p>
                        <p class="mt-1">${escapeHtml(place.vibe_tag)}</p>
                    </div>
                </div>
                <p class="mt-3 min-h-[2.5rem] text-xs leading-5 text-[#787b71]">${escapeHtml(place.note || "还没写备注")}</p>
                <div class="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[#eee8dd] pt-3">
                    <span class="text-[11px] font-semibold text-[#96978e]">${escapeHtml(lastOrderedText)}</span>
                    <div class="flex gap-1.5">
                        <button class="ghost-button rounded-lg px-2.5 py-1.5 text-[11px] font-bold" type="button" data-toggle-avoid="${place.id}">
                            ${place.is_avoid ? "恢复正常" : "标记踩雷"}
                        </button>
                        <button class="rounded-lg border border-[#ead9d3] bg-[#fff7f4] px-2.5 py-1.5 text-[11px] font-bold text-[#9b4d3e]" type="button" data-delete-place="${place.id}">
                            删除
                        </button>
                    </div>
                </div>
            </article>
        `;
    }

    function renderPlaces() {
        elements.placesCount.textContent = `${state.places.length} 家`;
        if (!state.places.length) {
            elements.placesList.innerHTML = `
                <div class="paper-card col-span-full rounded-2xl px-6 py-10 text-center text-sm text-[#7c7e74]">
                    外卖库还是空的，从上面收进第一家喜欢的店吧。
                </div>
            `;
            return;
        }
        elements.placesList.innerHTML = state.places.map(placeCardTemplate).join("");
    }

    async function loadPlaces() {
        try {
            state.places = await apiFetch("/api/takeout/places");
            renderPlaces();
        } catch (error) {
            elements.placesCount.textContent = "加载失败";
            elements.placesList.innerHTML = `
                <div class="paper-card col-span-full rounded-2xl px-6 py-8 text-center text-sm font-semibold text-[#874c3f]">
                    ${escapeHtml(error.message)}
                </div>
            `;
        }
    }

    async function addPlace(event) {
        event.preventDefault();
        const submitButton = $('button[type="submit"]', elements.addPlaceForm);
        const isAvoid = elements.placeIsAvoid.checked || elements.placeVibe.value === "踩雷避坑";
        const payload = {
            shop_name: elements.placeShopName.value.trim(),
            signature_dish: elements.placeSignature.value.trim(),
            price_level: elements.placePrice.value,
            vibe_tag: elements.placeVibe.value,
            note: elements.placeNote.value.trim(),
            is_avoid: isAvoid,
            last_ordered_at: null,
        };
        if (!payload.shop_name || !payload.signature_dish) {
            showToast("店铺名和必点菜不能为空", "error");
            return;
        }

        setButtonBusy(submitButton, true);
        try {
            await apiFetch("/api/takeout/places", {
                method: "POST",
                body: JSON.stringify(payload),
            });
            elements.addPlaceForm.reset();
            elements.placeIsAvoid.checked = false;
            showToast(isAvoid ? "已加入避雷库" : "已加入常点库");
            await loadPlaces();
        } catch (error) {
            showToast(error.message, "error");
        } finally {
            setButtonBusy(submitButton, false);
        }
    }

    async function toggleAvoid(placeId, button) {
        const place = state.places.find((item) => item.id === placeId);
        if (!place) {
            return;
        }
        setButtonBusy(button, true);
        try {
            await apiFetch(`/api/takeout/places/${placeId}`, {
                method: "PATCH",
                body: JSON.stringify({ is_avoid: !place.is_avoid }),
            });
            showToast(place.is_avoid ? "已恢复正常推荐" : "已移入避雷库");
            await loadPlaces();
        } catch (error) {
            setButtonBusy(button, false);
            showToast(error.message, "error");
        }
    }

    async function deletePlace(placeId, button) {
        const place = state.places.find((item) => item.id === placeId);
        if (!place) {
            return;
        }
        const confirmed = window.confirm(`确定从外卖库删除“${place.shop_name}”吗？`);
        if (!confirmed) {
            return;
        }
        setButtonBusy(button, true);
        try {
            const data = await apiFetch(`/api/takeout/places/${placeId}`, {
                method: "DELETE",
            });
            showToast(data.message);
            await loadPlaces();
        } catch (error) {
            setButtonBusy(button, false);
            showToast(error.message, "error");
        }
    }

    function bindEvents() {
        elements.tabCooking.addEventListener("click", () => activateTab("cooking"));
        elements.tabTakeout.addEventListener("click", () => activateTab("takeout"));

        $$('[role="tab"]').forEach((tab) => {
            tab.addEventListener("keydown", (event) => {
                if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
                    event.preventDefault();
                    const nextMode = tab === elements.tabCooking ? "takeout" : "cooking";
                    activateTab(nextMode, true);
                }
            });
        });

        elements.seasonalList.addEventListener("click", (event) => {
            const button = event.target.closest("[data-ingredient]");
            if (!button || state.cookingLoading) {
                return;
            }
            const ingredient = button.dataset.ingredient;
            state.activeIngredient = state.activeIngredient === ingredient ? "" : ingredient;
            state.cookingExcludeIds.clear();
            renderSeasonalIngredients();
            updateCookingContext();
            loadRecipes();
        });

        elements.cookingMaxMinutes.addEventListener("change", () => {
            state.cookingExcludeIds.clear();
            updateCookingContext();
            loadRecipes();
        });

        elements.cookingMode.addEventListener("change", () => {
            state.cookingExcludeIds.clear();
            updateCookingContext();
            loadRecipes();
        });

        elements.preferSeasonal.addEventListener("change", () => {
            state.cookingExcludeIds.clear();
            updateCookingContext();
            loadRecipes();
        });

        elements.cookingBlindBox.addEventListener("click", () => {
            state.cookingExcludeIds.clear();
            loadRecipes();
        });

        elements.cookingRefresh.addEventListener("click", () => {
            loadRecipes({ addCurrentToExclude: true });
        });

        elements.recipeGrid.addEventListener("change", (event) => {
            const checkbox = event.target.closest("[data-recipe-id]");
            if (!checkbox) {
                return;
            }
            const recipeId = Number(checkbox.dataset.recipeId);
            if (checkbox.checked) {
                state.selectedRecipeIds.add(recipeId);
            } else {
                state.selectedRecipeIds.delete(recipeId);
            }
            const card = checkbox.closest("[data-recipe-card]");
            if (card) {
                card.classList.toggle("is-selected", checkbox.checked);
            }
            updateSelectedRecipeCount();
        });

        elements.shoppingListButton.addEventListener("click", openShoppingList);
        elements.closeShoppingDialog.addEventListener("click", () => elements.shoppingDialog.close());
        elements.shoppingDialog.addEventListener("click", (event) => {
            if (event.target === elements.shoppingDialog) {
                elements.shoppingDialog.close();
            }
        });

        elements.takeoutBlindBox.addEventListener("click", () => drawTakeout());
        elements.takeoutRecommendation.addEventListener("click", (event) => {
            const orderButton = event.target.closest("[data-order-place-id]");
            if (orderButton) {
                markOrdered(Number(orderButton.dataset.orderPlaceId), orderButton);
            }
        });

        elements.addPlaceForm.addEventListener("submit", addPlace);
        elements.placeVibe.addEventListener("change", () => {
            if (elements.placeVibe.value === "踩雷避坑") {
                elements.placeIsAvoid.checked = true;
            }
        });

        elements.placesList.addEventListener("click", (event) => {
            const avoidButton = event.target.closest("[data-toggle-avoid]");
            if (avoidButton) {
                toggleAvoid(Number(avoidButton.dataset.toggleAvoid), avoidButton);
                return;
            }
            const deleteButton = event.target.closest("[data-delete-place]");
            if (deleteButton) {
                deletePlace(Number(deleteButton.dataset.deletePlace), deleteButton);
            }
        });
    }

    async function initialize() {
        updateDisplayDate();
        bindEvents();
        updateCookingContext();
        updateSelectedRecipeCount();
        await Promise.allSettled([
            loadSeasonalIngredients(),
            loadRecipes(),
            loadPlaces(),
        ]);
        drawTakeout({ addCurrentToExclude: false });
    }

    initialize();
})();
