(() => {
    "use strict";

    const $ = (selector, root = document) => root.querySelector(selector);
    const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

    const state = {
        currentMonth: Number(document.body.dataset.currentMonth || new Date().getMonth() + 1),
        activeType: "ingredients",
        items: {
            ingredients: [],
            recipes: [],
            takeout: [],
        },
        editingType: "",
        editingId: null,
    };

    const elements = {
        formDialog: $("#admin-form-dialog"),
        form: $("#admin-form"),
        formTitle: $("#admin-form-title"),
        formClose: $("#admin-form-close"),
        formCancel: $("#admin-form-cancel"),
        formSubmit: $("#admin-form-submit"),
        formItemId: $("#admin-form-item-id"),
        fieldsIngredients: $("#admin-fields-ingredients"),
        fieldsRecipes: $("#admin-fields-recipes"),
        fieldsTakeout: $("#admin-fields-takeout"),
        monthOptions: $("#admin-month-options"),
        ingredientName: $("#admin-ingredient-name"),
        ingredientCategory: $("#admin-ingredient-category"),
        ingredientRegion: $("#admin-ingredient-region"),
        ingredientTip: $("#admin-ingredient-tip"),
        recipeTitle: $("#admin-recipe-title"),
        recipeMealType: $("#admin-recipe-meal-type"),
        recipeMinutes: $("#admin-recipe-minutes"),
        recipeServings: $("#admin-recipe-servings"),
        recipeTags: $("#admin-recipe-tags"),
        recipeIngredients: $("#admin-recipe-ingredients"),
        recipeSteps: $("#admin-recipe-steps"),
        addIngredientRow: $("#admin-add-ingredient-row"),
        addStepRow: $("#admin-add-step-row"),
        takeoutShopName: $("#admin-takeout-shop-name"),
        takeoutSignature: $("#admin-takeout-signature"),
        takeoutPrice: $("#admin-takeout-price-field"),
        takeoutVibe: $("#admin-takeout-vibe-field"),
        takeoutAvoid: $("#admin-takeout-avoid-field"),
        takeoutLastOrdered: $("#admin-takeout-last-ordered"),
        takeoutNote: $("#admin-takeout-note"),
        ingredientsFilter: $("#admin-ingredients-filter"),
        recipesFilter: $("#admin-recipes-filter"),
        takeoutFilter: $("#admin-takeout-filter"),
        ingredientsQ: $("#admin-ingredients-q"),
        ingredientsCategory: $("#admin-ingredients-category"),
        ingredientsMonth: $("#admin-ingredients-month"),
        recipesQ: $("#admin-recipes-q"),
        recipesMealType: $("#admin-recipes-meal-type"),
        recipesMaxMinutes: $("#admin-recipes-max-minutes"),
        takeoutQ: $("#admin-takeout-q"),
        takeoutPriceFilter: $("#admin-takeout-price"),
        takeoutVibeFilter: $("#admin-takeout-vibe"),
        takeoutAvoidFilter: $("#admin-takeout-avoid"),
        ingredientsCount: $("#admin-ingredients-count"),
        recipesCount: $("#admin-recipes-count"),
        takeoutCount: $("#admin-takeout-count"),
        ingredientsList: $("#admin-ingredients-list"),
        recipesList: $("#admin-recipes-list"),
        takeoutList: $("#admin-takeout-list"),
        toastRegion: $("#toast-region"),
    };

    const paths = {
        ingredients: "/api/admin/ingredients",
        recipes: "/api/admin/recipes",
        takeout: "/api/admin/takeout",
    };

    const labels = {
        ingredients: "食材",
        recipes: "菜谱",
        takeout: "外卖店",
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

    function setButtonBusy(button, busy, label = "正在处理") {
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

    function populateMonths() {
        const months = Array.from({ length: 12 }, (_, index) => index + 1);
        elements.ingredientsMonth.innerHTML = [
            '<option value="">全部月份</option>',
            ...months.map((month) => `<option value="${month}">${month} 月</option>`),
        ].join("");
        elements.monthOptions.innerHTML = months.map((month) => `
            <label class="month-option relative">
                <input class="admin-month-checkbox" type="checkbox" value="${month}" aria-label="${month} 月">
                <span>${month} 月</span>
            </label>
        `).join("");
    }

    function itemName(type, item) {
        if (type === "ingredients") {
            return item.name;
        }
        if (type === "recipes") {
            return item.title;
        }
        return item.shop_name;
    }

    function actionsTemplate(type, itemId) {
        return `
            <div class="flex shrink-0 gap-1.5">
                <button class="ghost-button rounded-lg px-2.5 py-1.5 text-[11px] font-bold" type="button" data-admin-edit="${type}" data-item-id="${itemId}">编辑</button>
                <button class="rounded-lg border border-[#ead9d3] bg-[#fff7f4] px-2.5 py-1.5 text-[11px] font-bold text-[#9b4d3e]" type="button" data-admin-delete="${type}" data-item-id="${itemId}">删除</button>
            </div>
        `;
    }

    function renderIngredient(item) {
        const monthTags = item.months.map((month) => `<span class="tag tag-leaf">${month} 月</span>`).join("");
        return `
            <article class="paper-card rounded-2xl p-4">
                <div class="flex items-start justify-between gap-3">
                    <div>
                        <span class="tag tag-warm">${escapeHtml(item.category)}</span>
                        <h3 class="mt-2.5 font-serif text-xl font-black text-[#343d30]">${escapeHtml(item.name)}</h3>
                    </div>
                    ${actionsTemplate("ingredients", item.id)}
                </div>
                <div class="mt-3 flex flex-wrap gap-1.5">${monthTags}</div>
                <p class="mt-3 min-h-[2.5rem] text-xs leading-5 text-[#74786d]">${escapeHtml(item.tip || "还没有挑选小贴士")}</p>
                <p class="mt-3 border-t border-[#eee8dd] pt-3 text-[11px] font-semibold text-[#96978e]">地区：${escapeHtml(item.region)}</p>
            </article>
        `;
    }

    function renderRecipe(item) {
        const ingredients = item.ingredients.map((ingredient) => `${ingredient.name} ${ingredient.amount}`).join("、");
        const tags = item.season_tags
            .split(",")
            .map((tag) => tag.trim())
            .filter(Boolean)
            .map((tag) => `<span class="tag tag-neutral">${escapeHtml(tag)}</span>`)
            .join("");
        return `
            <article class="paper-card rounded-2xl p-4">
                <div class="flex items-start justify-between gap-3">
                    <div>
                        <div class="flex flex-wrap gap-1.5">
                            <span class="tag tag-warm">${escapeHtml(item.meal_type)}</span>
                            <span class="tag tag-leaf">${item.cook_minutes} 分钟</span>
                            <span class="tag tag-neutral">${item.servings} 人份</span>
                        </div>
                        <h3 class="mt-2.5 font-serif text-xl font-black text-[#343d30]">${escapeHtml(item.title)}</h3>
                    </div>
                    ${actionsTemplate("recipes", item.id)}
                </div>
                <p class="mt-3 line-clamp-2 text-xs leading-5 text-[#74786d]">食材：${escapeHtml(ingredients)}</p>
                <div class="mt-3 flex flex-wrap gap-1.5">${tags}</div>
                <p class="mt-3 border-t border-[#eee8dd] pt-3 text-[11px] font-semibold text-[#96978e]">共 ${item.ingredients.length} 样食材 · ${item.steps.length} 个步骤</p>
            </article>
        `;
    }

    function renderTakeout(item) {
        const statusTag = item.is_avoid === 1
            ? '<span class="tag tag-danger">踩雷拉黑</span>'
            : '<span class="tag tag-leaf">常点</span>';
        return `
            <article class="paper-card rounded-2xl p-4 ${item.is_avoid === 1 ? "border-[#ebc7bf] bg-[#fff9f6]" : ""}">
                <div class="flex items-start justify-between gap-3">
                    <div>
                        <div class="flex flex-wrap gap-1.5">
                            ${statusTag}
                            <span class="tag tag-warm">${escapeHtml(item.price_level)}</span>
                            <span class="tag tag-neutral">${escapeHtml(item.vibe_tag)}</span>
                        </div>
                        <h3 class="mt-2.5 font-serif text-xl font-black text-[#343d30]">${escapeHtml(item.shop_name)}</h3>
                        <p class="mt-1 text-sm font-bold text-[#9a5b45]">${escapeHtml(item.signature_dish)}</p>
                    </div>
                    ${actionsTemplate("takeout", item.id)}
                </div>
                <p class="mt-3 min-h-[2.5rem] text-xs leading-5 text-[#74786d]">${escapeHtml(item.note || "还没有备注")}</p>
                <p class="mt-3 border-t border-[#eee8dd] pt-3 text-[11px] font-semibold text-[#96978e]">上次下单：${item.last_ordered_at ? formatDate(item.last_ordered_at) : "未记录"}</p>
            </article>
        `;
    }

    function renderItems(type) {
        const listMap = {
            ingredients: elements.ingredientsList,
            recipes: elements.recipesList,
            takeout: elements.takeoutList,
        };
        const countMap = {
            ingredients: elements.ingredientsCount,
            recipes: elements.recipesCount,
            takeout: elements.takeoutCount,
        };
        const items = state.items[type];
        const list = listMap[type];
        countMap[type].textContent = `共 ${items.length} 条记录`;
        if (!items.length) {
            list.innerHTML = `
                <div class="paper-card col-span-full rounded-2xl px-6 py-10 text-center text-sm text-[#7c7e74]">
                    没有匹配的${labels[type]}，试试调整筛选条件或新增一条。
                </div>
            `;
            return;
        }
        const renderer = {
            ingredients: renderIngredient,
            recipes: renderRecipe,
            takeout: renderTakeout,
        }[type];
        list.innerHTML = items.map(renderer).join("");
    }

    function filterParameters(type) {
        const parameters = new URLSearchParams();
        if (type === "ingredients") {
            if (elements.ingredientsQ.value.trim()) parameters.set("q", elements.ingredientsQ.value.trim());
            if (elements.ingredientsCategory.value) parameters.set("category", elements.ingredientsCategory.value);
            if (elements.ingredientsMonth.value) parameters.set("month", elements.ingredientsMonth.value);
        } else if (type === "recipes") {
            if (elements.recipesQ.value.trim()) parameters.set("q", elements.recipesQ.value.trim());
            if (elements.recipesMealType.value) parameters.set("meal_type", elements.recipesMealType.value);
            if (elements.recipesMaxMinutes.value) parameters.set("max_minutes", elements.recipesMaxMinutes.value);
        } else {
            if (elements.takeoutQ.value.trim()) parameters.set("q", elements.takeoutQ.value.trim());
            if (elements.takeoutPriceFilter.value) parameters.set("price_level", elements.takeoutPriceFilter.value);
            if (elements.takeoutVibeFilter.value) parameters.set("vibe_tag", elements.takeoutVibeFilter.value);
            if (elements.takeoutAvoidFilter.value) parameters.set("is_avoid", elements.takeoutAvoidFilter.value);
        }
        return parameters;
    }

    async function loadSection(type = state.activeType) {
        const listMap = {
            ingredients: elements.ingredientsList,
            recipes: elements.recipesList,
            takeout: elements.takeoutList,
        };
        const countMap = {
            ingredients: elements.ingredientsCount,
            recipes: elements.recipesCount,
            takeout: elements.takeoutCount,
        };
        countMap[type].textContent = "正在加载";
        listMap[type].innerHTML = '<div class="paper-card col-span-full h-32 rounded-2xl"></div>';
        try {
            const parameters = filterParameters(type).toString();
            const data = await apiFetch(`${paths[type]}${parameters ? `?${parameters}` : ""}`);
            state.items[type] = data.items;
            renderItems(type);
        } catch (error) {
            countMap[type].textContent = "加载失败";
            listMap[type].innerHTML = `
                <div class="paper-card col-span-full rounded-2xl px-6 py-10 text-center text-sm font-semibold text-[#874c3f]">
                    ${escapeHtml(error.message)}
                </div>
            `;
        }
    }

    function activateSection(type) {
        state.activeType = type;
        $$("[data-admin-type]").forEach((button) => {
            button.setAttribute("aria-selected", String(button.dataset.adminType === type));
        });
        $$('[id^="admin-pane-"]').forEach((pane) => {
            pane.classList.toggle("hidden", pane.id !== `admin-pane-${type}`);
        });
        loadSection(type);
    }

    function setFieldVisibility(type) {
        elements.fieldsIngredients.classList.toggle("hidden", type !== "ingredients");
        elements.fieldsRecipes.classList.toggle("hidden", type !== "recipes");
        elements.fieldsTakeout.classList.toggle("hidden", type !== "takeout");
    }

    function ingredientRowTemplate(ingredient = {}) {
        return `
            <div class="admin-dynamic-row grid gap-2 rounded-xl border border-[#e9e1d5] bg-[#fffdf8] p-2 sm:grid-cols-[minmax(0,1fr)_minmax(0,.7fr)_auto]">
                <input class="soft-input recipe-ingredient-name" type="text" maxlength="80" placeholder="食材名称" value="${escapeHtml(ingredient.name || "")}">
                <input class="soft-input recipe-ingredient-amount" type="text" maxlength="80" placeholder="用量，例如 300g" value="${escapeHtml(ingredient.amount || "")}">
                <button class="ghost-button self-center rounded-lg px-3 py-2 text-xs font-bold" type="button" data-remove-admin-row>删除</button>
            </div>
        `;
    }

    function stepRowTemplate(step = "") {
        return `
            <div class="admin-dynamic-row grid gap-2 rounded-xl border border-[#e9e1d5] bg-[#fffdf8] p-2 sm:grid-cols-[minmax(0,1fr)_auto]">
                <textarea class="soft-input recipe-step-input min-h-[46px] resize-y" maxlength="500" rows="2" placeholder="描述这一步做法">${escapeHtml(step)}</textarea>
                <button class="ghost-button self-center rounded-lg px-3 py-2 text-xs font-bold" type="button" data-remove-admin-row>删除</button>
            </div>
        `;
    }

    function addIngredientRow(ingredient = {}) {
        elements.recipeIngredients.insertAdjacentHTML("beforeend", ingredientRowTemplate(ingredient));
    }

    function addStepRow(step = "") {
        elements.recipeSteps.insertAdjacentHTML("beforeend", stepRowTemplate(step));
    }

    function openForm(type, item = null) {
        populateMonths();
        state.editingType = type;
        state.editingId = item ? item.id : null;
        elements.form.reset();
        elements.formItemId.value = item ? String(item.id) : "";
        elements.formTitle.textContent = `${item ? "编辑" : "新增"}${labels[type]}`;
        setFieldVisibility(type);

        if (type === "ingredients") {
            elements.ingredientName.value = item?.name || "";
            elements.ingredientCategory.value = item?.category || "蔬菜";
            elements.ingredientRegion.value = item?.region || "通用";
            elements.ingredientTip.value = item?.tip || "";
            const selectedMonths = new Set(item?.months || [state.currentMonth]);
            $$(".admin-month-checkbox", elements.monthOptions).forEach((checkbox) => {
                checkbox.checked = selectedMonths.has(Number(checkbox.value));
            });
        } else if (type === "recipes") {
            elements.recipeTitle.value = item?.title || "";
            elements.recipeMealType.value = item?.meal_type || "素菜";
            elements.recipeMinutes.value = item?.cook_minutes || 20;
            elements.recipeServings.value = item?.servings || 2;
            elements.recipeTags.value = item?.season_tags || "";
            elements.recipeIngredients.innerHTML = "";
            elements.recipeSteps.innerHTML = "";
            (item?.ingredients?.length ? item.ingredients : [{}]).forEach(addIngredientRow);
            (item?.steps?.length ? item.steps : [""]).forEach(addStepRow);
        } else {
            elements.takeoutShopName.value = item?.shop_name || "";
            elements.takeoutSignature.value = item?.signature_dish || "";
            elements.takeoutPrice.value = item?.price_level || "20元内";
            elements.takeoutVibe.value = item?.vibe_tag || "快手解馋";
            elements.takeoutAvoid.value = String(item?.is_avoid ?? 0);
            elements.takeoutLastOrdered.value = item?.last_ordered_at || "";
            elements.takeoutNote.value = item?.note || "";
        }

        if (typeof elements.formDialog.showModal === "function") {
            elements.formDialog.showModal();
        } else {
            elements.formDialog.setAttribute("open", "");
        }
    }

    function closeForm() {
        elements.formDialog.close();
    }

    function collectPayload(type) {
        if (type === "ingredients") {
            const months = $$(".admin-month-checkbox:checked", elements.monthOptions)
                .map((checkbox) => Number(checkbox.value))
                .sort((left, right) => left - right);
            if (!months.length) {
                throw new Error("请至少选择一个适用月份");
            }
            return {
                name: elements.ingredientName.value.trim(),
                category: elements.ingredientCategory.value,
                months,
                region: elements.ingredientRegion.value.trim() || "通用",
                tip: elements.ingredientTip.value.trim(),
            };
        }
        if (type === "recipes") {
            const ingredients = $$(".admin-dynamic-row", elements.recipeIngredients).map((row) => ({
                name: $(".recipe-ingredient-name", row).value.trim(),
                amount: $(".recipe-ingredient-amount", row).value.trim(),
            })).filter((ingredient) => ingredient.name || ingredient.amount);
            if (!ingredients.length || ingredients.some((ingredient) => !ingredient.name || !ingredient.amount)) {
                throw new Error("请至少填写一行完整食材，并同时填写名称和用量");
            }
            const steps = $$(".recipe-step-input", elements.recipeSteps)
                .map((input) => input.value.trim())
                .filter(Boolean);
            if (!steps.length) {
                throw new Error("请至少填写一个做法步骤");
            }
            return {
                title: elements.recipeTitle.value.trim(),
                meal_type: elements.recipeMealType.value,
                cook_minutes: Number(elements.recipeMinutes.value),
                servings: Number(elements.recipeServings.value),
                ingredients,
                steps,
                season_tags: elements.recipeTags.value.trim(),
            };
        }
        return {
            shop_name: elements.takeoutShopName.value.trim(),
            signature_dish: elements.takeoutSignature.value.trim(),
            price_level: elements.takeoutPrice.value,
            vibe_tag: elements.takeoutVibe.value,
            note: elements.takeoutNote.value.trim(),
            is_avoid: Number(elements.takeoutAvoid.value),
            last_ordered_at: elements.takeoutLastOrdered.value || null,
        };
    }

    async function submitForm(event) {
        event.preventDefault();
        const type = state.editingType;
        const editingId = state.editingId;
        let payload;
        try {
            payload = collectPayload(type);
        } catch (error) {
            showToast(error.message, "error");
            return;
        }

        setButtonBusy(elements.formSubmit, true, "正在保存");
        try {
            const path = editingId ? `${paths[type]}/${editingId}` : paths[type];
            await apiFetch(path, {
                method: editingId ? "PUT" : "POST",
                body: JSON.stringify(payload),
            });
            closeForm();
            showToast(`${labels[type]}${editingId ? "已更新" : "已新增"}`);
            await loadSection(type);
        } catch (error) {
            showToast(error.message, "error");
        } finally {
            setButtonBusy(elements.formSubmit, false);
        }
    }

    async function deleteItem(type, itemId, button) {
        const item = state.items[type].find((candidate) => candidate.id === itemId);
        if (!item) {
            return;
        }
        if (!window.confirm(`确定删除【${itemName(type, item)}】吗？`)) {
            return;
        }
        setButtonBusy(button, true, "删除中");
        try {
            const data = await apiFetch(`${paths[type]}/${itemId}`, { method: "DELETE" });
            showToast(data.message);
            await loadSection(type);
        } catch (error) {
            setButtonBusy(button, false);
            showToast(error.message, "error");
        }
    }

    function bindEvents() {
        $$("[data-admin-type]").forEach((button) => {
            button.addEventListener("click", () => activateSection(button.dataset.adminType));
        });

        document.addEventListener("click", (event) => {
            const addButton = event.target.closest("[data-admin-add]");
            if (addButton) {
                openForm(addButton.dataset.adminAdd);
                return;
            }
            const resetButton = event.target.closest("[data-admin-reset]");
            if (resetButton) {
                const type = resetButton.dataset.adminReset;
                const formMap = {
                    ingredients: elements.ingredientsFilter,
                    recipes: elements.recipesFilter,
                    takeout: elements.takeoutFilter,
                };
                formMap[type].reset();
                loadSection(type);
                return;
            }
            const editButton = event.target.closest("[data-admin-edit]");
            if (editButton) {
                const type = editButton.dataset.adminEdit;
                const itemId = Number(editButton.dataset.itemId);
                const item = state.items[type].find((candidate) => candidate.id === itemId);
                if (item) {
                    openForm(type, item);
                }
                return;
            }
            const deleteButton = event.target.closest("[data-admin-delete]");
            if (deleteButton) {
                deleteItem(
                    deleteButton.dataset.adminDelete,
                    Number(deleteButton.dataset.itemId),
                    deleteButton,
                );
            }
        });

        elements.ingredientsFilter.addEventListener("submit", (event) => {
            event.preventDefault();
            loadSection("ingredients");
        });
        elements.recipesFilter.addEventListener("submit", (event) => {
            event.preventDefault();
            loadSection("recipes");
        });
        elements.takeoutFilter.addEventListener("submit", (event) => {
            event.preventDefault();
            loadSection("takeout");
        });

        elements.addIngredientRow.addEventListener("click", () => addIngredientRow());
        elements.addStepRow.addEventListener("click", () => addStepRow());
        elements.form.addEventListener("click", (event) => {
            const removeButton = event.target.closest("[data-remove-admin-row]");
            if (removeButton) {
                removeButton.closest(".admin-dynamic-row")?.remove();
            }
        });
        elements.form.addEventListener("submit", submitForm);
        elements.formClose.addEventListener("click", closeForm);
        elements.formCancel.addEventListener("click", closeForm);
        elements.formDialog.addEventListener("click", (event) => {
            if (event.target === elements.formDialog) {
                closeForm();
            }
        });
    }

    function updateDisplayDate() {
        const now = new Date();
        const label = $("#admin-date-label");
        if (label) {
            label.textContent = `${now.getFullYear()} · ${now.getMonth() + 1} 月`;
        }
    }

    updateDisplayDate();
    populateMonths();
    bindEvents();
    activateSection("ingredients");
})();
