(function () {
  const supplier = isSupplierPortal();
  const data = { orders: [], prices: [], items: [], itemGroups: [], vendors: [], accounts: [], audit: [], products: [], companies: [], boms: {}, locations: [], projects: [], salesOrders: [], requisitions: [] };
  const TITLES = { orders: "발주(양산품)", prices: "단가", items: "품목", products: "제품", vendors: "협력사", accounts: "계정", audit: "이력", sales: "영업", smd: "SMD", closing: "마감", requisitions: "구매청구", reqbox: "구매청구문서함" };
  const REQ_COMPANIES = ["(주)지에스테크", "지엠에스이모빌리티(주)"];
  const REQ_DEPARTMENTS = {
    "(주)지에스테크": ["주조", "생산", "설비보전", "품질", "해외영업 / 구매", "영업물류", "총무회계"],
    "지엠에스이모빌리티(주)": ["주조", "생산", "설비보전", "품질", "해외영업 / 구매", "영업물류", "총무회계"]
  };
  const SUPPLIER_VIEWS = { inbox: "발주서 수신", print: "발주서 출력", statement: "거래명세표 출력" };
  const ITEM_GROUPS = ["일반구매", "치공구", "양산품"];
  const ITEM_UNITS = ["EA", "M", "KG", "BOX"];
  let itemSeq = 1;
  let productSeq = 1;
  let locationSeq = 1;
  let projectSeq = 1;
  let salesOrderSeq = 1;
  let vendorSeq = 1;
  let orderSeq = 1;
  let noticeAction = null;
  let supplierSetup = false;
  const state = {
    module: "orders",
    selectedId: "",
    sortKey: "date",
    sortDir: "desc",
    split: 58,
    message: "",
    supplierCode: "",
    buyerRole: "",
    buyerGroup: "",
    buyerCompany: "",
    buyerDept: "",
    buyerName: "",
    buyerUsername: "",
    api: "API 확인 중",
    timer: 0,
    filters: {},
    productView: "info",
    salesView: "locations",
    ordersView: "list",
    supplierView: "inbox",
    poMonth: "",
    poFrom: "",
    poTo: "",
    poSheet: null,
    poLines: null,
    poDeleted: [],
    poSelected: "",
    poVendors: null,
    poVendorDirty: {},
    poVendorDeleted: [],
    poVendorSelected: "",
    poVendorAdding: false,
    poItemVendor: "",
    poItemAdding: false,
    poCatalogTab: "vendors",
    poLineDirty: {},
    poDirty: {},
    poError: "",
    poNumbers: {},
    poNumberMiss: {},
    poNumberFlight: null,
    poNumberFailed: "",
    smdView: "quality",
    compareOnlyDiff: false,
    materialProject: "",
    materialFrom: "",
    materialTo: "",
    materialBoard: null,
    materialDirty: {},
    materialMetaDirty: {},
    psiProject: "",
    psiFrom: "",
    psiTo: "",
    psiBoard: null,
    psiDirty: {},
    psiMetaDirty: {},
    psiSelectedPart: "",
    psiPanel: "daily",
    smdProject: "",
    smdFrom: "",
    smdTo: "",
    smdStage: 1,
    smdBoard: null,
    smdDirty: {},
    closingMonth: ""
  };

  const $ = (id) => document.getElementById(id);
  const today = new Date();
  $("today").textContent = formatDate(today);
  $("today").setAttribute("datetime", formatDate(today));

  const navRoot = document.querySelector(".nav");
  if (navRoot) {
    navRoot.addEventListener("click", (event) => {
      const button = event.target.closest(".nav-item");
      if (!button || button.disabled) return;
      const moduleName = button.dataset.module;
      if (!moduleName) return;
      if (button.dataset.treeToggle) {
        const treeKey = button.dataset.treeToggle;
        const tree = document.querySelector('.nav-tree[data-tree="' + treeKey + '"]');
        const owns = treeKey === "material"
          ? (isMaterialsView() || isPsiView())
          : treeKey === "orders"
            ? (state.module === "orders" && !isMaterialsView() && !isPsiView())
            : state.module === moduleName;
        const onOrdersList = treeKey === "orders" && state.module === "orders" && state.ordersView === "list";
        const alreadyOpen = tree && tree.classList.contains("is-open") && (treeKey === "orders" ? onOrdersList : owns);
        if (alreadyOpen) {
          setTreeOpen(treeKey, false);
          return;
        }
        if (treeKey === "material") openModule("orders", { ordersView: owns ? state.ordersView : "materials" });
        else if (moduleName === "sales") openModule("sales", { salesView: state.module === "sales" ? state.salesView : "locations" });
        else if (moduleName === "products") openModule("products", { productView: state.module === "products" ? state.productView : "info" });
        else if (treeKey === "orders") openModule("orders", { ordersView: "list" });
        else if (moduleName === "smd") openModule("smd", { smdView: state.module === "smd" ? state.smdView : "quality" });
        else openModule(moduleName);
        return;
      }
      if (button.dataset.salesView) {
        openModule("sales", { salesView: button.dataset.salesView });
        return;
      }
      if (button.dataset.productView) {
        openModule("products", { productView: button.dataset.productView });
        return;
      }
      if (button.dataset.ordersView) {
        openModule("orders", { ordersView: button.dataset.ordersView });
        return;
      }
      if (button.dataset.supplierView) {
        openModule("orders", { supplierView: button.dataset.supplierView });
        return;
      }
      if (button.dataset.smdView) {
        openModule("smd", { smdView: button.dataset.smdView });
        return;
      }
      openModule(moduleName);
    });
  }

  if (supplier) applySupplierShell();
  else applyBuyerShell();
  setSupplierSetup(false);
  openModule("orders");
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
  checkApi();
  window.addEventListener("resize", () => {
    if (isPoFormView()) fitPoDayColumns();
  });
  const logout = $("logout");
  if (logout) logout.addEventListener("click", logoutSession);
  const loginForm = $("login-form");
  if (loginForm) loginForm.addEventListener("submit", submitLogin);
  const noticeOk = $("notice-ok");
  if (noticeOk) {
    noticeOk.addEventListener("click", () => {
      const action = noticeAction;
      closeNotice();
      if (action) action();
    });
  }
  const noticeCancel = $("notice-cancel");
  if (noticeCancel) noticeCancel.addEventListener("click", closeNotice);
  const notice = $("notice");
  if (notice) {
    notice.addEventListener("keydown", (event) => {
      if (event.key !== "Escape" && event.key !== "Enter") return;
      event.preventDefault();
      if (event.key === "Escape") {
        closeNotice();
        return;
      }
      const action = noticeAction;
      closeNotice();
      if (action) action();
    });
  }

  function normalizeSalesView(view) {
    if (view === "orders") return "orders";
    if (view === "projects") return "projects";
    if (view === "revisions") return "revisions";
    if (view === "weeks") return "weeks";
    if (view === "compare") return "compare";
    return "locations";
  }

  function normalizeSupplierView(view) {
    return SUPPLIER_VIEWS[view] ? view : "inbox";
  }

  function supplierViewLabel() {
    return SUPPLIER_VIEWS[normalizeSupplierView(state.supplierView)];
  }

  function normalizeOrdersView(view) {
    if (view === "materials") return "materials";
    if (view === "psi") return "psi";
    if (view === "poform") return "poform";
    if (view === "poitems" || view === "povendors") return "poitems";
    return "list";
  }

  function isMaterialsView() {
    return state.module === "orders" && state.ordersView === "materials";
  }

  function isPsiView() {
    return state.module === "orders" && state.ordersView === "psi";
  }

  function isPoFormView() {
    return state.module === "orders" && state.ordersView === "poform";
  }

  function isPoCatalogView() {
    return state.module === "orders" && state.ordersView === "poitems";
  }

  function isPoVendorView() {
    return isPoCatalogView() && state.poCatalogTab !== "items";
  }

  function isPoItemsView() {
    return isPoCatalogView() && state.poCatalogTab === "items";
  }

  function normalizeSmdView(view) {
    return view === "quality" ? "quality" : "quality";
  }

  function isSmdQualityView() {
    return state.module === "smd" && state.smdView === "quality";
  }

  function setTreeOpen(treeKey, open) {
    const tree = document.querySelector('.nav-tree[data-tree="' + treeKey + '"]');
    if (!tree) return;
    tree.classList.toggle("is-open", !!open);
    const children = tree.querySelector(".nav-children");
    if (children) children.hidden = !open;
    const parent = tree.querySelector(".nav-parent");
    if (parent) parent.setAttribute("aria-expanded", open ? "true" : "false");
  }

  function syncNavTree() {
    document.querySelectorAll(".nav-item").forEach((button) => {
      let active = false;
      if (button.dataset.supplierView) {
        active = supplier && state.module === "orders" && state.supplierView === button.dataset.supplierView;
      } else if (button.dataset.salesView) {
        active = state.module === "sales" && state.salesView === button.dataset.salesView;
      } else if (button.dataset.productView) {
        active = state.module === "products" && state.productView === button.dataset.productView;
      } else if (button.dataset.ordersView) {
        active = state.module === "orders" && state.ordersView === button.dataset.ordersView;
      } else if (button.dataset.smdView) {
        active = state.module === "smd" && state.smdView === button.dataset.smdView;
      } else if (button.classList.contains("nav-parent")) {
        if (button.dataset.treeToggle === "material") active = isMaterialsView() || isPsiView();
        else if (button.dataset.treeToggle === "orders") active = state.module === "orders" && !isMaterialsView() && !isPsiView();
        else active = button.dataset.module === state.module;
      } else {
        active = button.dataset.module === state.module;
      }
      button.classList.toggle("is-active", active);
    });
    setTreeOpen("sales", state.module === "sales");
    setTreeOpen("products", state.module === "products");
    setTreeOpen("orders", state.module === "orders" && !isMaterialsView() && !isPsiView());
    setTreeOpen("material", isMaterialsView() || isPsiView());
    setTreeOpen("smd", state.module === "smd");
  }

  function openModule(name, options) {
    options = options || {};
    if (supplier && name !== "orders") name = "orders";
    if (!supplier && !canOpenModule(name)) {
      toast("권한이 없는 메뉴입니다.");
      name = defaultModuleForGroup();
    } else if (name === "accounts" && !isBuyerAdmin()) {
      toast("관리자만 계정을 관리할 수 있습니다.");
      name = defaultModuleForGroup();
    }
    if (state.module === "orders" && name !== "orders") {
      discardOrderDrafts();
    }
    if (state.module === "orders" && name === "orders") {
      const nextOrdersView = options.ordersView ? normalizeOrdersView(options.ordersView) : state.ordersView;
      if (state.ordersView === "list" && (nextOrdersView === "materials" || nextOrdersView === "psi" || nextOrdersView === "poform" || nextOrdersView === "poitems")) discardOrderDrafts();
    }
    if (state.module === "prices" && name !== "prices") {
      discardPriceDrafts();
    }
    if (state.module === "sales" && state.salesView === "orders") {
      const nextSalesView = name !== "sales"
        ? null
        : (options.salesView ? normalizeSalesView(options.salesView) : state.salesView);
      if (nextSalesView !== "orders") discardSalesOrderDrafts();
    }
    state.module = name;
    state.message = "";
    if (name !== "products") state.productView = "info";
    else if (options.productView) state.productView = options.productView === "bom" ? "bom" : "info";
    if (name !== "sales") state.salesView = "locations";
    else if (options.salesView) {
      state.salesView = normalizeSalesView(options.salesView);
    }
    if (name !== "orders") state.ordersView = "list";
    else if (options.ordersView) {
      state.ordersView = normalizeOrdersView(options.ordersView);
      if (state.ordersView === "poitems") state.poCatalogTab = "vendors";
    }
    if (supplier && options.supplierView) state.supplierView = normalizeSupplierView(options.supplierView);
    if (name !== "smd") state.smdView = "quality";
    else if (options.smdView) state.smdView = normalizeSmdView(options.smdView);
    state.sortKey = name === "orders" && state.ordersView === "list" ? "date" : name === "audit" ? "at" : name === "accounts" ? "username" : name === "sales" && state.salesView === "orders" ? "doc_no" : "code";
    state.sortDir = name === "prices" || name === "items" || name === "products" || name === "vendors" || name === "accounts" || name === "sales" || name === "smd" ? "asc" : "desc";
    if (!supplier && name === "prices" && pendingPriceRequests() > 0) {
      state.filters = { status: isBuyerApprover() ? "검토완료" : "승인대기" };
    } else {
      state.filters = {};
    }
    syncNavTree();
    $("crumb").textContent = supplier && name === "orders" ? supplierViewLabel() : isMaterialsView() ? "소재관리" : isPsiView() ? "PSI 관리" : isPoFormView() ? "발주서" : isPoVendorView() ? "발주업체" : isPoItemsView() ? "발주품목" : isSmdQualityView() ? "양품관리" : TITLES[name];
    renderCriteria();
    state.selectedId = firstId(filtered());
    if (name === "products" && state.productView === "bom") {
      const product = selectedProduct();
      if (product && !product.draft) {
        delete product._bomLines;
        productBomLines(product);
      }
    }
    renderCommand();
    renderWorkspace();
    renderStatus();
    if (isMaterialsView()) {
      ensureMaterialRange();
      if (!state.materialProject) {
        const names = materialProjectNames();
        if (names.length) state.materialProject = names[0];
      }
      loadMaterialBoard(false);
    }
    if (isPoFormView()) {
      ensurePoRange();
      loadPoSheet(false);
    }
    if (isPoCatalogView()) {
      loadPoVendors(false);
      loadPoLines(false);
    }
    if (isPsiView()) {
      ensurePsiRange();
      if (!state.psiProject) {
        const names = materialProjectNames();
        if (names.length) state.psiProject = names[0];
      }
      loadPsiBoard(false);
    }
    if (isSmdQualityView()) {
      ensureSmdRange();
      if (!state.smdProject) {
        const names = materialProjectNames();
        if (names.length) state.smdProject = names[0];
      }
      if (String(state.smdProject || "").toUpperCase() !== "BEV3") state.smdStage = 1;
      loadSmdBoard(false);
    }
  }

  function renderCommand() {
    const bar = $("command");
    bar.replaceChildren();
    const spec = commands();
    spec.forEach((item, index) => {
      if (item === "|") {
        bar.append(el("span", { class: "sep-v" }));
        return;
      }
      const enabled = item.enable ? item.enable() : true;
      bar.append(el("button", {
        type: "button",
        class: "btn" + (item.kind ? " " + item.kind : ""),
        disabled: enabled ? null : "disabled",
        onclick: () => {
          if (item.enable && !item.enable()) return;
          item.run();
          renderCommand();
          renderStatus();
        }
      }, item.label));
      void index;
    });
  }

  function commands() {
    if (supplier) return supplierCommands();
    if (state.module === "smd") {
      if (isSmdQualityView()) {
        const dirty = Object.keys(state.smdDirty).length;
        return [
          { label: "조회", kind: "primary", run: () => loadSmdBoard(true) },
          {
            label: dirty ? "저장(" + dirty + ")" : "저장",
            kind: dirty ? "primary" : "",
            enable: () => dirty > 0,
            run: saveSmdBoard
          },
          "|",
          {
            label: "이번주",
            run: () => {
              applySmdWeekRange(0);
              loadSmdBoard(true);
            }
          },
          {
            label: "다음2주",
            run: () => {
              applySmdWeekRange(0, 13);
              loadSmdBoard(true);
            }
          },
          "|",
          { label: "인쇄", enable: () => !!state.smdBoard, run: printCurrent }
        ];
      }
      return [{ label: "조회", kind: "primary", run: () => toast("SMD") }];
    }
    if (state.module === "orders") {
      if (isPoFormView()) {
        const dirty = Object.keys(state.poDirty).length;
        return [
          { label: "조회", kind: "primary", run: () => loadPoSheet(true) },
          {
            label: dirty ? "저장(" + dirty + ")" : "저장",
            kind: dirty ? "primary" : "",
            enable: () => dirty > 0,
            run: savePoQuantities
          },
          "|",
          { label: "PDF", enable: () => (state.poLines || []).length > 0, run: savePoFormPdf },
          { label: "발주서 발송", kind: "primary", enable: () => (state.poLines || []).length > 0, run: sendPoSheet }
        ];
      }
      if (isPoVendorView()) {
        const dirty = Object.keys(state.poVendorDirty).length + (state.poVendorDeleted || []).length;
        return [
          { label: "조회", kind: "primary", run: () => loadPoVendors(true) },
          { label: "추가", run: addPoVendor },
          {
            label: "삭제",
            kind: "danger",
            enable: () => !!state.poVendorSelected,
            run: deletePoVendor
          },
          {
            label: dirty ? "저장(" + dirty + ")" : "저장",
            kind: dirty ? "primary" : "",
            enable: () => dirty > 0,
            run: savePoVendors
          }
        ];
      }
      if (isPoItemsView()) {
        const dirty = Object.keys(state.poLineDirty).length + (state.poDeleted || []).length;
        return [
          { label: "조회", kind: "primary", run: () => loadPoLines(true) },
          { label: "추가", enable: () => !!String(state.poItemVendor || "").trim(), run: beginPoItemAdd },
          {
            label: "삭제",
            kind: "danger",
            enable: () => !!state.poSelected,
            run: deletePoLine
          },
          {
            label: dirty ? "저장(" + dirty + ")" : "저장",
            kind: dirty ? "primary" : "",
            enable: () => dirty > 0,
            run: savePoLines
          },
          "|",
          { label: "인쇄", enable: () => poItemRows().length > 0, run: printCurrent }
        ];
      }
      if (isMaterialsView()) {
        const dirty = Object.keys(state.materialDirty).length + Object.keys(state.materialMetaDirty).length;
        return [
          { label: "조회", kind: "primary", run: () => loadMaterialBoard(true) },
          {
            label: dirty ? "저장(" + dirty + ")" : "저장",
            kind: dirty ? "primary" : "",
            enable: () => dirty > 0,
            run: saveMaterialBoard
          },
          "|",
          {
            label: "이번주",
            run: () => {
              applyMaterialWeekRange(0);
              loadMaterialBoard(true);
            }
          },
          {
            label: "다음2주",
            run: () => {
              applyMaterialWeekRange(0, 13);
              loadMaterialBoard(true);
            }
          },
          "|",
          { label: "인쇄", enable: () => !!(state.materialBoard && (state.materialBoard.products || []).length), run: printCurrent }
        ];
      }
      if (isPsiView()) {
        const dirty = Object.keys(state.psiDirty).length + Object.keys(state.psiMetaDirty).length;
        return [
          { label: "조회", kind: "primary", run: () => loadPsiBoard(true) },
          {
            label: dirty ? "저장(" + dirty + ")" : "저장",
            kind: dirty ? "primary" : "",
            enable: () => dirty > 0,
            run: savePsiBoard
          },
          "|",
          { label: "추가", run: addPsiItem },
          {
            label: "삭제",
            kind: "danger",
            enable: () => !!(state.psiSelectedPart && state.psiBoard && (state.psiBoard.items || []).some((row) => row.part_no === state.psiSelectedPart)),
            run: deleteSelectedPsiItem
          },
          "|",
          {
            label: "이번주",
            run: () => {
              applyPsiWeekRange(0);
              loadPsiBoard(true);
            }
          },
          {
            label: "다음2주",
            run: () => {
              applyPsiWeekRange(0, 13);
              loadPsiBoard(true);
            }
          },
          "|",
          { label: "인쇄", enable: () => !!(state.psiBoard && (state.psiBoard.items || []).length), run: printCurrent }
        ];
      }
      const order = selectedOrder();
      return [
        { label: "조회", kind: "primary", run: () => toast(countText(filtered().length)) },
        "|",
        { label: "신규", run: newOrder },
        { label: "저장", enable: () => order && order.status === "작성", run: saveOrder },
        "|",
        { label: "확정", enable: () => order && order.status === "작성", run: confirmOrder },
        {
          label: "삭제",
          kind: "danger",
          enable: () => order && order.status === "작성",
          run: deleteOrder
        },
        { label: "발주취소", kind: "danger", enable: () => order && order.status === "확정", run: cancelOrder },
        "|",
        { label: "인쇄", enable: () => !!order && !order.draft, run: printCurrent }
      ];
    }
    if (state.module === "prices") {
      const price = selectedPrice();
      return [
        { label: "조회", kind: "primary", run: () => toast(countText(filtered().length)) },
        "|",
        { label: "신규", run: newPrice },
        { label: "저장", enable: () => price && price.draft, run: savePrice },
        "|",
        {
          label: "검토",
          enable: () => isBuyerStaff() && price && price.status === "승인대기",
          run: () => decidePrice("검토")
        },
        {
          label: "승인",
          enable: () => isBuyerApprover() && price && price.status === "검토완료",
          run: () => decidePrice("승인")
        },
        {
          label: "반려",
          kind: "danger",
          enable: () => canRejectPrice(price),
          run: () => decidePrice("반려")
        },
        "|",
        { label: "인쇄", run: printCurrent }
      ];
    }
    if (state.module === "items") {
      const item = selectedItem();
      const inUse = !item || item.use !== "중지";
      return [
        { label: "조회", kind: "primary", run: () => toast(countText(filtered().length)) },
        "|",
        { label: "신규", run: newItem },
        { label: "저장", enable: () => !!item, run: saveItem },
        "|",
        {
          label: inUse ? "사용중지" : "사용재개",
          kind: inUse ? "danger" : "",
          enable: () => item && !item.draft,
          run: () => setItemUse(inUse ? "중지" : "사용")
        },
        "|",
        { label: "분류관리", run: openGroupManager },
        "|",
        { label: "인쇄", enable: () => !!item && !item.draft, run: printCurrent }
      ];
    }
    if (state.module === "products") {
      const product = selectedProduct();
      const inUse = !product || product.use !== "중지";
      const onBom = state.productView === "bom";
      return [
        { label: "조회", kind: "primary", run: () => toast(countText(filtered().length)) },
        "|",
        { label: "신규", enable: () => !onBom, run: newProduct },
        {
          label: "저장",
          enable: () => !!product && (!onBom || !product.draft),
          run: () => (onBom ? saveProductBom() : saveProduct())
        },
        {
          label: "행추가",
          enable: () => onBom && product && !product.draft,
          run: addProductBomLine
        },
        "|",
        {
          label: inUse ? "사용중지" : "사용재개",
          kind: inUse ? "danger" : "",
          enable: () => !onBom && product && !product.draft,
          run: () => setProductUse(inUse ? "중지" : "사용")
        },
        {
          label: "BOM삭제",
          kind: "danger",
          enable: () => onBom && product && !product.draft && productBomLines(product).some((line) => line.code),
          run: deleteProductBom
        },
        "|",
        { label: "인쇄", enable: () => !!product && !product.draft, run: printCurrent }
      ];
    }
    if (state.module === "vendors") {
      const vendor = selectedVendor();
      const inUse = !vendor || vendor.use !== "중지";
      return [
        { label: "조회", kind: "primary", run: () => toast(countText(filtered().length)) },
        "|",
        { label: "신규", run: newVendor },
        { label: "저장", enable: () => !!vendor, run: saveVendor },
        "|",
        {
          label: inUse ? "사용중지" : "사용재개",
          kind: inUse ? "danger" : "",
          enable: () => vendor && !vendor.draft,
          run: () => setVendorUse(inUse ? "중지" : "사용")
        },
        {
          label: "비밀번호 초기화",
          kind: "danger",
          enable: () => vendor && !vendor.draft,
          run: resetVendorPassword
        },
        "|",
        { label: "인쇄", enable: () => !!vendor && !vendor.draft, run: printCurrent }
      ];
    }
    if (state.module === "reqbox") {
      const row = selectedRequisition();
      return [
        { label: "조회", kind: "primary", run: () => loadSuppliers() },
        "|",
        { label: "저장", kind: "primary", enable: () => !!(row && isPurchaseViewer() && row.status === "부서승인"), run: saveRequisition }
      ];
    }
    if (state.module === "requisitions") {
      const row = selectedRequisition();
      const writer = isReqOnly() && state.buyerRole === "buyer";
      const approver = isReqOnly() && state.buyerRole === "approver";
      const editable = !!(row && writer && (row.draft || row.status === "작성" || row.status === "반려"));
      return [
        { label: "조회", kind: "primary", run: () => loadSuppliers() },
        "|",
        { label: "신규", enable: () => writer, run: newRequisition },
        { label: "저장", kind: "primary", enable: () => editable, run: saveRequisition },
        { label: "결재요청", enable: () => !!(row && writer && !row.draft && (row.status === "작성" || row.status === "반려")), run: submitRequisition },
        { label: "승인", kind: "primary", enable: () => !!(row && approver && row.status === "결재중"), run: approveRequisition },
        { label: "반려", kind: "danger", enable: () => !!(row && approver && row.status === "결재중"), run: rejectRequisition },
        "|",
        { label: "삭제", kind: "danger", enable: () => !!(row && writer && (row.draft || row.status === "작성" || row.status === "반려")), run: deleteRequisition }
      ];
    }
    if (state.module === "accounts") {
      const account = selectedAccount();
      const inUse = !account || account.use !== "중지";
      return [
        { label: "조회", kind: "primary", run: () => toast(countText(filtered().length)) },
        "|",
        { label: "신규", run: newAccount },
        { label: "저장", enable: () => !!account, run: saveAccount },
        "|",
        {
          label: inUse ? "사용중지" : "사용재개",
          kind: inUse ? "danger" : "",
          enable: () => account && !account.draft,
          run: () => setAccountUse(inUse ? "중지" : "사용")
        },
        {
          label: "비밀번호 변경",
          enable: () => account && !account.draft,
          run: changeAccountPassword
        },
        "|",
        { label: "인쇄", enable: () => !!account && !account.draft, run: printCurrent }
      ];
    }
    if (state.module === "closing") {
      return [
        { label: "조회", kind: "primary", run: () => toast((state.closingMonth || "이번 달") + " 마감") },
        "|",
        { label: "인쇄", enable: () => false, run: printCurrent }
      ];
    }
    if (state.module === "sales") {
      const onProjects = state.salesView === "projects";
      const onRevisions = state.salesView === "revisions";
      const onOrders = state.salesView === "orders";
      const onWeeks = state.salesView === "weeks";
      const onCompare = state.salesView === "compare";
      const record = onWeeks || onCompare
        ? null
        : onOrders
          ? selectedSalesOrder()
          : onProjects
            ? selectedProject()
            : onRevisions
              ? selectedRevision()
              : selectedLocation();
      const inUse = !record || record.use !== "중지";
      if (onWeeks) {
        return [
          { label: "조회", kind: "primary", run: () => toast(countText(filtered().length)) },
          "|",
          { label: "인쇄", enable: () => filtered().length > 0, run: printCurrent }
        ];
      }
      if (onCompare) {
        return [
          { label: "조회", kind: "primary", run: () => toast(countText(filtered().length)) },
          "|",
          {
            label: state.compareOnlyDiff ? "전체보기" : "변경만",
            kind: state.compareOnlyDiff ? "primary" : "",
            run: () => {
              state.compareOnlyDiff = !state.compareOnlyDiff;
              state.selectedId = firstId(filtered());
              paintList();
              renderCommand();
              renderStatus();
              paintTab();
            }
          },
          { label: "인쇄", enable: () => filtered().length > 0, run: printCurrent }
        ];
      }
      return [
        { label: "조회", kind: "primary", run: () => toast(countText(filtered().length)) },
        "|",
        {
          label: onOrders ? "EDI등록" : "신규",
          run: () => (onOrders ? newSalesOrder() : onProjects ? newProject() : onRevisions ? newRevision() : newLocation())
        },
        {
          label: "저장",
          enable: () => !!record && (onOrders ? !!record.draft : true),
          run: () => (onOrders ? saveSalesOrder() : onProjects ? saveProject() : onRevisions ? saveRevision() : saveLocation())
        },
        {
          label: "스케줄",
          kind: onOrders && record && !record.draft && (!record._lineView || record._lineView === "lines") ? "primary" : "",
          enable: () => onOrders && record && !record.draft,
          run: () => setSalesOrderLineView("lines")
        },
        {
          label: "변경이력",
          kind: onOrders && record && !record.draft && record._lineView === "changes" ? "primary" : "",
          enable: () => onOrders && record && !record.draft && (record.changes || []).length > 0,
          run: () => setSalesOrderLineView("changes")
        },
        "|",
        {
          label: inUse ? "사용중지" : "사용재개",
          kind: inUse ? "danger" : "",
          enable: () => !onOrders && record && !record.draft,
          run: () => (
            onProjects
              ? setProjectUse(inUse ? "중지" : "사용")
              : onRevisions
                ? setRevisionUse(inUse ? "중지" : "사용")
                : setLocationUse(inUse ? "중지" : "사용")
          )
        },
        {
          label: "삭제",
          kind: "danger",
          enable: () => record && !record.draft && !onRevisions,
          run: () => (onOrders ? deleteSalesOrder() : onProjects ? deleteProject() : deleteLocation())
        },
        "|",
        { label: "인쇄", enable: () => !!record && !record.draft, run: printCurrent }
      ];
    }
    return [
      { label: "조회", kind: "primary", run: () => toast(countText(filtered().length)) },
      "|",
      { label: "인쇄", run: printCurrent }
    ];
  }

  function supplierCommands() {
    const record = selectedRecord();
    if (state.module === "orders") {
      const order = selectedOrder();
      const search = { label: "조회", kind: "primary", run: () => toast(countText(filtered().length)) };
      if (state.supplierView === "print") {
        return [search, "|", { label: "발주서 출력", enable: () => !!order, run: () => (order && order.hasPdf ? openOrderPdf(order) : printCurrent()) }];
      }
      if (state.supplierView === "statement") {
        return [search, "|", { label: "거래명세표 출력", enable: () => order && order.status === "확정", run: printStatementCurrent }];
      }
      return [search, "|", { label: "발주서 PDF", enable: () => !!(order && order.hasPdf), run: () => openOrderPdf(order) }];
    }
    if (state.module === "prices") {
      const price = selectedPrice();
      return [
        { label: "조회", kind: "primary", run: () => toast(countText(filtered().length)) },
        "|",
        { label: "변경요청", enable: () => price && price.status === "적용중", run: requestPrice },
        "|",
        { label: "인쇄", enable: () => !!price, run: printCurrent }
      ];
    }
    return [
      { label: "조회", kind: "primary", run: () => toast(countText(filtered().length)) },
      "|",
      { label: "인쇄", enable: () => state.module === "audit" || !!record, run: printCurrent }
    ];
  }

  function buyerCompanyName() {
    return "(주)지에스테크";
  }

  function isSupplierPortal() {
    const configured = window.SCM_CONFIG && window.SCM_CONFIG.portal;
    if (configured === "supplier") return true;
    if (location.hostname === "b2bpart.netlify.app") return true;
    return new URLSearchParams(location.search).get("portal") === "supplier";
  }

  function supplierCompany() {
    const rows = data.vendors.filter((vendor) => vendor.code && !vendor.draft);
    return rows.length === 1 ? rows[0] : { code: "", name: "", contact: "" };
  }

  function readAccessToken() {
    const local = window.localStorage.getItem("scm.accessToken");
    if (local) return local;
    const session = window.sessionStorage.getItem("scm.accessToken");
    if (session) {
      window.localStorage.setItem("scm.accessToken", session);
      window.sessionStorage.removeItem("scm.accessToken");
      return session;
    }
    return "";
  }

  function writeAccessToken(token) {
    window.localStorage.setItem("scm.accessToken", token);
    window.sessionStorage.removeItem("scm.accessToken");
  }

  function clearAccessToken() {
    window.localStorage.removeItem("scm.accessToken");
    window.sessionStorage.removeItem("scm.accessToken");
  }

  function authHeaders(json) {
    const headers = { Accept: "application/json" };
    if (json) headers["Content-Type"] = "application/json";
    const token = readAccessToken();
    if (token) headers.Authorization = "Bearer " + token;
    return headers;
  }

  function fetchList(path) {
    return fetch(apiBase() + path, { headers: authHeaders(false) })
      .then(async (response) => {
        if (response.status === 401 || response.status === 403) {
          forceLogout();
          return [];
        }
        if (!response.ok) return [];
        const body = await response.json().catch(() => []);
        return Array.isArray(body) ? body : [];
      })
      .catch(() => []);
  }

  function itemGroupNames() {
    if (data.itemGroups.length) return data.itemGroups.map((row) => row.name);
    return ITEM_GROUPS.slice();
  }

  function loadSuppliers() {
    Promise.all([
      fetchList("/orders"),
      fetchList("/prices"),
      fetchList("/items"),
      supplier ? Promise.resolve([]) : fetchList("/item-groups"),
      fetchList("/suppliers"),
      supplier || !isBuyerAdmin() ? Promise.resolve([]) : fetchList("/buyers"),
      fetchList("/audit"),
      supplier ? Promise.resolve([]) : fetchList("/products"),
      supplier ? Promise.resolve([]) : fetchList("/companies"),
      supplier ? Promise.resolve([]) : fetchList("/boms"),
      supplier ? Promise.resolve([]) : fetchList("/receiving-locations"),
      supplier ? Promise.resolve([]) : fetchList("/sales-projects"),
      supplier ? Promise.resolve([]) : fetchList("/sales-orders"),
      supplier || !(canSeeRequisitions() || canSeeReqBox()) ? Promise.resolve([]) : fetchList("/purchase-requests")
    ]).then(([orders, prices, items, itemGroups, vendors, accounts, audit, products, companies, boms, locations, projects, salesOrders, requisitions]) => {
      if (supplier && !readAccessToken()) return;
      const drafts = {
        orders: data.orders.filter((row) => row.draft),
        prices: data.prices.filter((row) => row.draft),
        items: data.items.filter((row) => row.draft),
        vendors: data.vendors.filter((row) => row.draft),
        accounts: data.accounts.filter((row) => row.draft),
        products: data.products.filter((row) => row.draft),
        locations: data.locations.filter((row) => row.draft),
        projects: data.projects.filter((row) => row.draft),
        // EDI 초안은 목록·재조회에 남기지 않음 (저장 전까지 등록으로 취급하지 않음)
        salesOrders: []
      };
      data.orders = drafts.orders.concat(orders);
      data.prices = drafts.prices.concat(prices);
      data.items = drafts.items.concat(items);
      data.itemGroups = itemGroups;
      data.products = drafts.products.concat(products);
      data.companies = companies;
      data.locations = drafts.locations.concat(locations);
      data.projects = drafts.projects.concat(projects || []);
      data.salesOrders = drafts.salesOrders.concat(salesOrders || []).filter((row) => row.draft || String(row.doc_no || "").trim());
      const reqDrafts = (data.requisitions || []).filter((row) => row.draft);
      data.requisitions = reqDrafts.concat(requisitions || []);
      data._ediWeekBoard = null;
      data._ediCompareBoard = null;
      data.boms = {};
      (boms || []).forEach((row) => {
        if (row && row.product) data.boms[row.product] = row;
      });
      let vendorRows = vendors.map((row) => Object.assign({ savedName: row.name }, row));
      if (supplier && state.supplierCode) {
        const code = String(state.supplierCode).toUpperCase();
        vendorRows = vendorRows.filter((row) => String(row.code || "").toUpperCase() === code);
      }
      data.vendors = drafts.vendors.concat(vendorRows);
      data.accounts = drafts.accounts.concat(accounts.map((row) => Object.assign({ password: "", savedUsername: row.username }, row)));
      data.audit = audit;
      if (supplier) {
        const company = supplierCompany();
        const companyNode = document.querySelector(".session strong");
        if (companyNode && company.name) companyNode.textContent = company.name;
        const person = $("session-name");
        if (person && company.contact) person.textContent = company.contact;
      }
      if (!filtered().some((row) => rowId(row) === state.selectedId) && !isDraftSelected()) {
        state.selectedId = firstId(filtered());
      }
      if (isMaterialsView() && !state.materialProject) {
        const names = materialProjectNames();
        if (names.length) state.materialProject = names[0];
      }
      if (isPsiView() && !state.psiProject) {
        const names = materialProjectNames();
        if (names.length) state.psiProject = names[0];
      }
      if (isSmdQualityView() && !state.smdProject) {
        const names = materialProjectNames();
        if (names.length) state.smdProject = names[0];
      }
      renderCriteria();
      renderWorkspace();
      renderCommand();
      renderStatus();
      renderPendingSignals();
      if (isMaterialsView()) loadMaterialBoard(false);
      if (isPsiView()) loadPsiBoard(false);
      if (isSmdQualityView()) loadSmdBoard(false);
      if (isPoFormView()) loadPoSheet(false);
      if (isPoCatalogView()) {
        loadPoVendors(false);
        loadPoLines(false);
      }
    });
  }

  function isBuyerAdmin() {
    return !supplier && state.buyerRole === "admin";
  }

  function isBuyerStaff() {
    return !supplier && state.buyerRole === "buyer";
  }

  function isBuyerApprover() {
    return !supplier && state.buyerRole === "approver";
  }

  function buyerRoleLabel(role) {
    if (role === "admin") return "관리자";
    if (role === "approver") return "승인자";
    return "담당";
  }

  function buyerRoleFoot(role) {
    if (isSmdGroupOnly()) return "SMD";
    if (isSalesGroupOnly()) return "영업";
    if (isReqOnly()) return role === "approver" ? "구매청구 승인" : "구매청구 담당";
    if (role === "admin") return "구매 관리자";
    if (role === "approver") return "구매 승인자";
    return "구매 담당";
  }

  function isSmdGroupOnly() {
    return !supplier && String(state.buyerGroup || "").trim() === "SMD";
  }

  function isSalesGroupOnly() {
    return !supplier && String(state.buyerGroup || "").trim() === "영업";
  }

  function isPurchaseViewer() {
    const group = String(state.buyerGroup || "").trim();
    return !supplier && (state.buyerRole === "admin" || group === "구매" || group === "ADMIN");
  }

  function isReqShared() {
    return String(state.buyerCompany || "").trim() === "전체" && String(state.buyerDept || "").trim() === "전체";
  }

  function isReqGroup() {
    return !supplier && String(state.buyerGroup || "").trim() === "구매청구";
  }

  function isReqOnly() {
    if (supplier || isPurchaseViewer()) return false;
    if (isReqGroup()) return true;
    return !!String(state.buyerCompany || "").trim() && !!String(state.buyerDept || "").trim();
  }

  function canSeeRequisitions() {
    return isReqOnly();
  }

  function canSeeReqBox() {
    return isPurchaseViewer();
  }

  function isReqModule() {
    return state.module === "requisitions" || state.module === "reqbox";
  }

  function canOpenModule(name) {
    if (supplier) return true;
    if (isReqOnly()) return name === "requisitions";
    if (isSmdGroupOnly()) return name === "smd";
    if (isSalesGroupOnly()) return name === "sales";
    if (name === "requisitions") return canSeeRequisitions();
    if (name === "reqbox") return canSeeReqBox();
    return true;
  }

  function defaultModuleForGroup() {
    if (isReqOnly()) return "requisitions";
    if (isSmdGroupOnly()) return "smd";
    if (isSalesGroupOnly()) return "sales";
    return "orders";
  }

  function syncGroupNav() {
    if (supplier) return;
    const smdOnly = isSmdGroupOnly();
    const salesOnly = isSalesGroupOnly();
    const reqOnly = isReqOnly();
    const limited = smdOnly || salesOnly || reqOnly;
    const hide = (node, on) => {
      if (node) node.hidden = !!on;
    };
    hide($("nav-orders"), limited);
    hide($("nav-material"), limited);
    hide(document.querySelector('.nav > .nav-item[data-module="prices"]'), limited);
    hide(document.querySelector('.nav > .nav-item[data-module="items"]'), limited);
    hide($("nav-products"), limited);
    hide(document.querySelector('.nav > .nav-item[data-module="vendors"]'), limited);
    hide($("nav-smd"), reqOnly || salesOnly);
    hide($("nav-requisitions"), !canSeeRequisitions());
    hide($("nav-reqbox"), !canSeeReqBox());
    hide($("nav-sales"), smdOnly || reqOnly);
    hide(document.querySelector('.nav > .nav-item[data-module="closing"]'), limited);
    hide(document.querySelector('.nav > .nav-item[data-module="audit"]'), limited);
    const accountsNav = $("nav-accounts");
    if (accountsNav) accountsNav.hidden = limited || !isBuyerAdmin();
    if (isReqOnly() && state.module !== "requisitions") {
      openModule("requisitions");
    } else if (smdOnly && state.module !== "smd") {
      openModule("smd", { smdView: "quality" });
    } else if (salesOnly && state.module !== "sales") {
      openModule("sales", { salesView: "locations" });
    } else if (!isBuyerAdmin() && state.module === "accounts") {
      openModule(defaultModuleForGroup());
    } else if (state.module === "requisitions" && !canSeeRequisitions()) {
      openModule(defaultModuleForGroup());
    } else if (state.module === "reqbox" && !canSeeReqBox()) {
      openModule(defaultModuleForGroup());
    }
  }

  function syncAccountsNav() {
    if (supplier) return;
    syncGroupNav();
  }

  function canRejectPrice(price) {
    return !!(isBuyerApprover() && price && price.status === "검토완료");
  }

  function pendingPriceRequests() {
    if (supplier) return 0;
    if (isBuyerApprover()) {
      return data.prices.filter((row) => !row.draft && row.status === "검토완료").length;
    }
    return data.prices.filter((row) => !row.draft && row.status === "승인대기").length;
  }

  function pendingPriceLabel() {
    return isBuyerApprover() ? "검토완료" : "변경요청";
  }

  function renderPendingSignals() {
    const button = document.querySelector('.nav-item[data-module="prices"]');
    if (!button) return;
    let badge = button.querySelector(".nav-badge");
    const count = pendingPriceRequests();
    if (count > 0) {
      if (!badge) {
        badge = el("span", { class: "nav-badge" });
        button.append(badge);
      }
      badge.textContent = String(count);
      badge.hidden = false;
      badge.setAttribute("aria-label", pendingPriceLabel() + " " + count + "건");
    } else if (badge) {
      badge.hidden = true;
      badge.textContent = "";
      badge.removeAttribute("aria-label");
    }
  }

  function applySaved(record, body) {
    const saved = body.record || body;
    Object.assign(record, saved);
    record.draft = false;
    delete record.tempId;
    state.selectedId = rowId(record);
    if (body.audit) data.audit.unshift(body.audit);
    paintList();
    paintDetail();
    renderCommand();
    renderStatus();
    renderPendingSignals();
    return record;
  }

  function applyBuyerShell() {
    document.title = "구매 포털";
    document.documentElement.dataset.portal = "buyer";
    const brand = document.querySelector(".brand-text strong");
    if (brand) brand.textContent = "구매 포털";
    const company = document.querySelector(".session strong");
    if (company) company.textContent = "(주)지에스테크";
    const loginTitle = document.querySelector("#login h1");
    if (loginTitle) loginTitle.textContent = "(주)지에스테크 구매 포털";
    const userLabel = document.querySelector("#login-user-label span");
    if (userLabel) userLabel.textContent = "아이디";
    const accountsNav = $("nav-accounts");
    if (accountsNav) accountsNav.hidden = true;
    const salesNav = $("nav-sales");
    if (salesNav) salesNav.hidden = false;
    const productsNav = $("nav-products");
    if (productsNav) productsNav.hidden = false;
    const smdNav = $("nav-smd");
    if (smdNav) smdNav.hidden = false;
    const closingNav = document.querySelector('.nav > .nav-item[data-module="closing"]');
    if (closingNav) closingNav.hidden = false;
    const help = $("login-help");
    if (help) {
      help.replaceChildren(
        el("p", {}, "1. 관리자·담당·승인자 아이디로 로그인합니다. 계정은 DB에서 관리합니다."),
        el("p", {}, "2. 단가 변경요청은 협력사가 하고, 담당은 검토, 승인자는 결제 공문 첨부 후 최종승인·반려합니다."),
        el("p", {}, "3. 계정 메뉴는 관리자만 사용할 수 있습니다. 계정은 ADMIN(포털전체)·영업·회계·생산·SMD·구매·구매청구 그룹으로 구분하며, SMD 그룹은 SMD 메뉴만, 영업 그룹은 영업 메뉴만, 구매청구 그룹은 구매청구 메뉴만 사용합니다."),
        el("p", {}, "4. 제품은 회사((주)지에스테크·지엠에스이모빌리티(주))별 생산품이며 BOM 기준으로 씁니다."),
        el("p", {}, "5. 영업 탭에서 입고처·프로젝트·수주(EDI PDF)를 관리합니다. 수주는 PDF 불러오기로 스케줄 테이블을 등록합니다."),
        el("p", {}, "6. SMD 양품관리: 일반 프로젝트는 SMD 단일 표, BEV3만 1차·2차기입입니다. 저장 시 PSI 소요에 반영됩니다."),
        el("p", {}, "7. 소재 > PSI 관리: 양산품·부자재 입고·재고를 기입합니다. 소요량은 SMD(조립·불량)에서 자동 반영됩니다."),
        el("p", {}, "8. 마감 메뉴에서 월별 마감을 관리합니다."),
        el("p", {}, "9. 최초 관리자만 시드하고, 담당·승인자는 계정 메뉴에서 만듭니다.")
      );
    }
  }

  function applySupplierShell() {
    TITLES.vendors = "회사정보";
    document.title = "협력사 포털";
    document.documentElement.dataset.portal = "supplier";
    const brand = document.querySelector(".brand-text strong");
    if (brand) brand.textContent = "협력사 포털";
    const role = document.querySelector(".session-key");
    if (role) role.textContent = "협력사";
    const company = document.querySelector(".session strong");
    if (company) company.textContent = supplierCompany().name;
    const name = $("session-name");
    if (name) name.textContent = supplierCompany().contact;
    const foot = document.querySelector(".nav-foot");
    if (foot) foot.textContent = "협력사";
    document.querySelectorAll(".nav > .nav-item, .nav > .nav-tree").forEach((node) => {
      if (node.dataset.supplierView) node.hidden = false;
      else node.remove();
    });
    const loginTitle = document.querySelector("#login h1");
    if (loginTitle) loginTitle.textContent = "(주)지에스테크 협력사 포털";
    const userLabel = document.querySelector("#login-user-label span");
    if (userLabel) userLabel.textContent = "협력사코드";
    const help = $("login-help");
    if (help) {
      help.replaceChildren(
        el("p", {}, "1. 구매사에 등록된 협력사코드를 입력하고 로그인합니다."),
        el("p", {}, "2. 처음이거나 초기화 직후면 비밀번호를 8자 이상으로 두 번 입력해 설정합니다."),
        el("p", {}, "3. 이미 설정한 뒤에는 같은 비밀번호로 로그인합니다."),
        el("p", {}, "4. 발주서 수신에서 받은 발주를 확인하고, 발주서·거래명세표(구매사 지정 양식)를 출력합니다."),
        el("p", {}, "5. 비밀번호를 잊으면 구매사에 초기화를 요청하세요.")
      );
    }
  }

  function renderCriteria() {
    const box = $("criteria");
    box.replaceChildren();
    if (state.module === "smd") {
      ensureSmdRange();
      const projectNames = materialProjectNames();
      if (!state.smdProject && projectNames.length) state.smdProject = projectNames[0];
      const projectSelect = select("smdProject", projectNames.length ? projectNames : [""], state.smdProject || "");
      projectSelect.addEventListener("change", () => {
        state.smdProject = projectSelect.value || "";
        state.filters.smdProject = state.smdProject;
        if (String(state.smdProject || "").toUpperCase() !== "BEV3") state.smdStage = 1;
        loadSmdBoard(true);
      });
      const fromInput = el("input", { type: "date", "data-filter": "smdFrom", value: state.smdFrom || "" });
      const toInput = el("input", { type: "date", "data-filter": "smdTo", value: state.smdTo || "" });
      fromInput.addEventListener("change", () => {
        state.smdFrom = fromInput.value || "";
        state.filters.smdFrom = state.smdFrom;
      });
      toInput.addEventListener("change", () => {
        state.smdTo = toInput.value || "";
        state.filters.smdTo = state.smdTo;
      });
      box.append(
        field("프로젝트", projectSelect),
        field("시작", fromInput),
        field("종료", toInput),
        field("검색", searchInput("q", "제품코드, 제품명, ST"))
      );
    } else if (state.module === "orders") {
      if (isPoFormView()) {
        ensurePoRange();
        const fromInput = el("input", { type: "date", "data-filter": "poFrom", value: state.poFrom || "" });
        const toInput = el("input", { type: "date", "data-filter": "poTo", value: state.poTo || "" });
        box.append(
          field("시작", fromInput),
          field("종료", toInput),
          field("업체", textInput("vendor", "vendor", "")),
          field("검색", searchInput("q", "품번, 품명"))
        );
      } else if (isPoVendorView()) {
        box.append(field("검색", searchInput("q", "업체코드, 업체명")));
      } else if (isPoItemsView()) {
        const vendorSelect = el("select");
        vendorSelect.append(el("option", { value: "" }, "업체 선택"));
        poVendorChoices().forEach((vendor) => {
          const label = vendor.code ? vendor.code + "  " + vendor.name : vendor.name;
          vendorSelect.append(el("option", { value: vendor.name, selected: vendor.name === state.poItemVendor ? "selected" : null }, label));
        });
        vendorSelect.addEventListener("change", () => {
          state.poItemVendor = vendorSelect.value || "";
          state.poItemAdding = false;
          state.poSelected = "";
          paintList();
          renderCommand();
          renderStatus();
        });
        box.append(field("업체", vendorSelect), field("검색", searchInput("q", "품번, 품명")));
      } else if (isMaterialsView()) {
        ensureMaterialRange();
        const projectNames = materialProjectNames();
        if (!state.materialProject && projectNames.length) state.materialProject = projectNames[0];
        const projectSelect = select("materialProject", projectNames.length ? projectNames : [""], state.materialProject || "");
        projectSelect.addEventListener("change", () => {
          state.materialProject = projectSelect.value || "";
          state.filters.materialProject = state.materialProject;
          loadMaterialBoard(true);
        });
        const fromInput = el("input", { type: "date", "data-filter": "materialFrom", value: state.materialFrom || "" });
        const toInput = el("input", { type: "date", "data-filter": "materialTo", value: state.materialTo || "" });
        fromInput.addEventListener("change", () => {
          state.materialFrom = fromInput.value || "";
          state.filters.materialFrom = state.materialFrom;
        });
        toInput.addEventListener("change", () => {
          state.materialTo = toInput.value || "";
          state.filters.materialTo = state.materialTo;
        });
        box.append(
          field("프로젝트", projectSelect),
          field("시작", fromInput),
          field("종료", toInput),
          field("검색", searchInput("q", "제품코드, 제품명, 설변계보"))
        );
      } else if (isPsiView()) {
        ensurePsiRange();
        const projectNames = materialProjectNames();
        if (!state.psiProject && projectNames.length) state.psiProject = projectNames[0];
        if (state.psiProject && projectNames.length && projectNames.indexOf(state.psiProject) < 0) {
          state.psiProject = projectNames[0];
        }
        const projectSelect = select(
          "psiProject",
          projectNames.length ? projectNames : [""],
          state.psiProject || (projectNames[0] || "")
        );
        if (!projectNames.length) {
          projectSelect.disabled = true;
          projectSelect.title = "제품/프로젝트 데이터 로딩 후 표시됩니다";
        }
        projectSelect.addEventListener("change", () => {
          state.psiProject = projectSelect.value || "";
          state.filters.psiProject = state.psiProject;
          loadPsiBoard(true);
        });
        const fromInput = el("input", { type: "date", "data-filter": "psiFrom", value: state.psiFrom || "" });
        const toInput = el("input", { type: "date", "data-filter": "psiTo", value: state.psiTo || "" });
        fromInput.addEventListener("change", () => {
          state.psiFrom = fromInput.value || "";
          state.filters.psiFrom = state.psiFrom;
        });
        toInput.addEventListener("change", () => {
          state.psiTo = toInput.value || "";
          state.filters.psiTo = state.psiTo;
        });
        box.append(
          field("프로젝트", projectSelect),
          field("시작", fromInput),
          field("종료", toInput),
          field("검색", searchInput("q", "PART NO, 업체, 규격, 사용제품"))
        );
      } else {
        const fields = [
          field("발주일", dateInput("from", "2026-01-01"), el("span", { class: "tilde" }, "~"), dateInput("to", "2026-12-31")),
          supplier && state.supplierView === "statement"
            ? null
            : field("상태", select("status", supplier ? ["전체", "확정", "취소"] : ["전체", "작성", "확정", "취소"], "전체"))
        ].filter(Boolean);
        if (!supplier) fields.push(field("협력사", textInput("vendor", "vendor", "")));
        fields.push(field("검색", searchInput("q", "문서번호, 품목")));
        box.append.apply(box, fields);
      }
    } else if (state.module === "prices") {
      const statusValue = state.filters.status || "전체";
      const fields = [
        field("상태", select("status", supplier ? ["전체", "적용중", "승인대기", "검토완료", "종료"] : ["전체", "작성", "적용중", "승인대기", "검토완료", "종료"], statusValue))
      ];
      if (!supplier) fields.push(field("협력사", textInput("vendor", "vendor", "")));
      fields.push(field("검색", searchInput("q", "품목코드, 품목명")));
      box.append.apply(box, fields);
    } else if (state.module === "items") {
      box.append(
        field("사용", select("use", ["전체", "사용", "중지"], "전체")),
        field("분류", select("group", ["전체", ...itemGroupNames()], "전체")),
        field("검색", searchInput("q", "품목코드, 품목명, 규격"))
      );
    } else if (state.module === "products") {
      const companyNames = data.companies.filter((row) => row.use !== "중지").map((row) => row.name);
      box.append(
        field("사용", select("use", ["전체", "사용", "중지"], "전체")),
        field("회사", select("company", ["전체", ...companyNames], "전체")),
        field("검색", searchInput("q", "제품코드, 제품명, 프로젝트"))
      );
    } else if (state.module === "vendors") {
      box.append(
        field("사용", select("use", ["전체", "사용", "중지"], "전체")),
        field("분류", select("group", ["전체", ...itemGroupNames()], "전체")),
        field("검색", searchInput("q", "협력사코드, 협력사명, 담당자"))
      );
    } else if (isReqModule()) {
      const statuses = state.module === "reqbox" && state.buyerRole !== "admin" ? ["전체", "부서승인"] : ["전체", "작성", "결재중", "부서승인", "반려"];
      const lockedCompany = isReqOnly() && !isReqShared() && state.buyerCompany;
      const companies = lockedCompany ? [state.buyerCompany] : ["전체", ...REQ_COMPANIES];
      box.append(
        field("상태", select("status", statuses, "전체")),
        field("회사", select("company", companies, lockedCompany ? state.buyerCompany : "전체")),
        field("검색", searchInput("q", "문서번호, 부서, 품명"))
      );
    } else if (state.module === "accounts") {
      box.append(
        field("그룹", select("group", ["전체", ...accountGroupNames()], "전체")),
        field("역할", select("role", ["전체", "관리자", "담당", "승인자"], "전체")),
        field("사용", select("use", ["전체", "사용", "중지"], "전체")),
        field("검색", searchInput("q", "아이디, 이름"))
      );
    } else if (state.module === "closing") {
      ensureClosingMonth();
      const companyNames = data.companies.filter((row) => row.use !== "중지").map((row) => row.name);
      const monthInput = el("input", {
        type: "month",
        "data-filter": "closingMonth",
        value: state.closingMonth || ""
      });
      monthInput.addEventListener("change", () => {
        state.closingMonth = monthInput.value || "";
        state.filters.closingMonth = state.closingMonth;
      });
      box.append(
        field("마감월", monthInput),
        field("회사", select("company", ["전체", ...companyNames], "전체")),
        field("검색", searchInput("q", "협력사, 품목, 비고"))
      );
    } else if (state.module === "sales") {
      const companyNames = data.companies.filter((row) => row.use !== "중지").map((row) => row.name);
      const onProjects = state.salesView === "projects";
      const onRevisions = state.salesView === "revisions";
      const onOrders = state.salesView === "orders";
      const onWeeks = state.salesView === "weeks";
      const onCompare = state.salesView === "compare";
      if (onOrders || onWeeks || onCompare) {
        box.append(
          field("회사", select("company", ["전체", ...companyNames], "전체")),
          field("검색", searchInput("q", onCompare ? "품번, 품명, 입고처, 회사" : onWeeks ? "품번, 품명, 입고처, 회사" : "문서번호, 입고처, 파일명, 품번"))
        );
      } else {
        box.append(
          field("사용", select("use", ["전체", "사용", "중지"], "전체")),
          field("회사", select("company", ["전체", ...companyNames], "전체")),
          field(
            "검색",
            searchInput(
              "q",
              onProjects ? "코드, 프로젝트명" : onRevisions ? "설변코드, 원제품, 제품명, 프로젝트" : "코드, 주소"
            )
          )
        );
      }
    } else {
      box.append(
        field("작업", select("action", ["전체", "변경요청", "검토", "승인", "반려", "등록"], "전체")),
        field("검색", searchInput("q", "대상, 사용자, 내용"))
      );
    }
    state.filters = readFilters();
    box.oninput = onFilter;
    box.onchange = onFilter;
  }

  function onFilter() {
    state.filters = readFilters();
    if (isPoFormView()) {
      const nextFrom = state.filters.poFrom || "";
      const nextTo = state.filters.poTo || "";
      if ((nextFrom && nextFrom !== state.poFrom) || (nextTo && nextTo !== state.poTo)) {
        if (nextFrom && nextTo && nextTo < nextFrom) {
          toast("종료일은 시작일 이후여야 합니다.");
          return;
        }
        if (nextFrom && nextTo && poRangeSpan(nextFrom, nextTo) > 92) {
          toast("기간은 93일까지 조회할 수 있습니다.");
          return;
        }
        if (nextFrom) state.poFrom = nextFrom;
        if (nextTo) state.poTo = nextTo;
        loadPoCells(true);
        return;
      }
    }
    const rows = filtered();
    if (!rows.some((row) => rowId(row) === state.selectedId) && !isDraftSelected()) {
      state.selectedId = firstId(rows);
    }
    paintList();
    paintDetail();
    renderCommand();
    renderStatus();
  }

  function readFilters() {
    const filters = {};
    $("criteria").querySelectorAll("[data-filter]").forEach((node) => {
      filters[node.dataset.filter] = node.value.trim();
    });
    return filters;
  }

  function renderWorkspace() {
    const root = $("composite");
    root.replaceChildren();
    if (state.module === "audit") {
      root.append(pane("audit-pane", "변경 이력", "audit-cap"));
      paintList();
      paintTab();
      return;
    }
    if (state.module === "closing") {
      const list = pane("list-pane week-board-pane", listCaption(), "list-cap");
      list.style.flexBasis = "100%";
      root.append(list);
      paintList();
      paintTab();
      return;
    }
    if (isSmdQualityView() || isMaterialsView() || isPsiView() || isPoFormView() || isPoCatalogView() || (state.module === "sales" && (state.salesView === "weeks" || state.salesView === "compare"))) {
      const list = pane("list-pane week-board-pane", listCaption(), "list-cap");
      list.style.flexBasis = "100%";
      root.append(list);
      paintList();
      paintTab();
      return;
    }
    const list = pane("list-pane", listCaption(), "list-cap");
    const splitter = el("div", { class: "splitter", role: "separator", "aria-orientation": "vertical", "aria-label": "목록 너비" });
    const detail = pane("detail-pane", detailCaption(), "detail-cap");
    const split = isReqModule() ? Math.min(state.split, 38) : state.split;
    list.style.flexBasis = split + "%";
    root.append(list, splitter, detail);
    wireSplitter(splitter, list);
    paintList();
    paintDetail();
    paintTab();
  }

  function paintList() {
    const host = $("composite").querySelector(".list-pane .grid-scroll, .audit-pane .grid-scroll");
    if (!host) return;
    if (isPoFormView()) {
      paintPoForm(host);
      return;
    }
    if (isPoCatalogView()) {
      paintPoCatalog(host);
      return;
    }
    if (isSmdQualityView()) {
      const board = state.smdBoard;
      const wrap = el("div");
      if (board && board.has_stage2) {
        const tabs = el("div", { class: "smd-stage-tabs" });
        const tab1 = el("button", { type: "button", class: state.smdStage === 1 ? "is-active" : "" }, "1차기입");
        const tab2 = el("button", { type: "button", class: state.smdStage === 2 ? "is-active" : "" }, "2차기입");
        tab1.addEventListener("click", () => {
          if (state.smdStage === 1) return;
          state.smdStage = 1;
          loadSmdBoard(true);
        });
        tab2.addEventListener("click", () => {
          if (state.smdStage === 2) return;
          state.smdStage = 2;
          loadSmdBoard(true);
        });
        tabs.append(tab1, tab2);
        wrap.append(tabs);
      }
      if (!board) {
        wrap.append(el("div", { class: "material-empty" }, "프로젝트를 선택하고 조회하세요. 설변 계보의 최신 제품만 표시됩니다."));
      } else if (Number(board.stage) === 2) {
        wrap.append(buildSmdStage2Table(board));
      } else {
        wrap.append(buildSmdStage1Table(board, filteredSmdProducts(board)));
      }
      host.replaceChildren(wrap);
      const meta = document.querySelector(".list-pane .cap-meta, .audit-pane .cap-meta");
      if (meta) {
        const dirty = Object.keys(state.smdDirty).length;
        if (!board) meta.textContent = "양품관리";
        else if (Number(board.stage) === 2) {
          meta.textContent = (board.project || "") + " · 2차기입 · 그룹 " + ((board.groups || []).length) + " · 일수 " + (board.days || []).length + (dirty ? " · 미저장 " + dirty : "");
        } else {
          const products = filteredSmdProducts(board);
          const stageLabel = board.has_stage2 ? "1차기입" : "SMD";
          meta.textContent = (board.project || "") + " · " + stageLabel + " · 제품 " + products.length + " · 일수 " + (board.days || []).length + (dirty ? " · 미저장 " + dirty : "");
        }
      }
      host.onclick = null;
      host.onkeydown = null;
      paintTab();
      return;
    }
    if (isMaterialsView()) {
      const board = state.materialBoard;
      if (!board) {
        host.replaceChildren(el("div", { class: "material-empty" }, "프로젝트를 선택하고 조회하세요. 설변 계보의 최신 제품만 표시됩니다."));
      } else {
        const products = filteredMaterialProducts(board);
        host.replaceChildren(buildMaterialBoardTable(board, products));
      }
      const meta = document.querySelector(".list-pane .cap-meta, .audit-pane .cap-meta");
      if (meta) {
        const products = board ? filteredMaterialProducts(board) : [];
        const dirty = Object.keys(state.materialDirty).length + Object.keys(state.materialMetaDirty).length;
        meta.textContent = board
          ? (board.project || "") +
            (board.edi_linked ? " · 출하수량·발주배분" : "") +
            " · SMD양품·불량" +
            " · 제품 " +
            products.length +
            " · 일수 " +
            (board.days || []).length +
            (dirty ? " · 미저장 " + dirty : "")
          : "소재관리";
      }
      host.onclick = null;
      host.onkeydown = null;
      paintTab();
      return;
    }
    if (isPsiView()) {
      const board = state.psiBoard;
      const wrap = el("div", { class: "material-wrap" });
      if (board && board.template === "bev3") {
        const tabs = el("div", { class: "smd-stage-tabs" });
        const tabDaily = el("button", {
          type: "button",
          class: "smd-stage-tab" + (state.psiPanel !== "st" ? " is-active" : "")
        }, "일자 PSI");
        const tabSt = el("button", {
          type: "button",
          class: "smd-stage-tab" + (state.psiPanel === "st" ? " is-active" : "")
        }, "ST별 소요");
        tabDaily.addEventListener("click", () => {
          if (state.psiPanel === "daily") return;
          state.psiPanel = "daily";
          paintList();
        });
        tabSt.addEventListener("click", () => {
          if (state.psiPanel === "st") return;
          state.psiPanel = "st";
          paintList();
        });
        tabs.append(tabDaily, tabSt);
        wrap.append(tabs);
      } else {
        state.psiPanel = "daily";
      }
      if (!board) {
        wrap.append(el("div", { class: "material-empty" }, "프로젝트를 선택하고 조회하세요. 자재추가 후 PART NO 단위로 기입합니다."));
      } else if (board.template === "bev3" && state.psiPanel === "st") {
        wrap.append(buildPsiStTables(board));
      } else {
        wrap.append(buildPsiBoardTable(board, filteredPsiItems(board)));
      }
      host.replaceChildren(wrap);
      const meta = document.querySelector(".list-pane .cap-meta, .audit-pane .cap-meta");
      if (meta) {
        const items = board ? filteredPsiItems(board) : [];
        const dirty = Object.keys(state.psiDirty).length + Object.keys(state.psiMetaDirty).length;
        const tmpl = board && board.template === "bev3" ? "BEV3" : "일반";
        if (!board) meta.textContent = "PSI 관리";
        else if (state.psiPanel === "st") {
          meta.textContent = (board.project || "") + " · ST별 소요 " + ((board.st_tables || []).length) + "공정";
        } else {
          meta.textContent =
            (board.project || "") +
            " · " +
            tmpl +
            (board.smd_linked ? " · SMD연동" : "") +
            " · 자재 " +
            items.length +
            " · 일수 " +
            (board.days || []).length +
            (dirty ? " · 미저장 " + dirty : "");
        }
      }
      host.onclick = null;
      host.onkeydown = null;
      paintTab();
      return;
    }
    if (state.module === "closing") {
      ensureClosingMonth();
      const wrap = el("div", { class: "material-wrap" });
      wrap.append(
        el(
          "div",
          { class: "material-empty" },
          (state.closingMonth || "마감월") +
            " 마감 화면입니다. 조회 조건(마감월·회사)을 선택한 뒤 [조회]하세요. 상세 마감 표는 이어서 구성합니다."
        )
      );
      host.replaceChildren(wrap);
      const meta = document.querySelector(".list-pane .cap-meta, .audit-pane .cap-meta");
      if (meta) {
        const company = (state.filters && state.filters.company) || "전체";
        meta.textContent = (state.closingMonth || "") + " · 회사 " + company;
      }
      host.onclick = null;
      host.onkeydown = null;
      paintTab();
      return;
    }
    if (state.module === "sales" && state.salesView === "compare") {
      const board = ediCompareBoard();
      const products = compareVisibleProducts(board);
      const table = buildCompareExcelTable(board, products);
      host.replaceChildren(table);
      const meta = document.querySelector(".list-pane .cap-meta, .audit-pane .cap-meta");
      if (meta) {
        meta.textContent = "제품 " + products.length + " · 주차 " + board.weeks.length + (state.compareOnlyDiff ? " (변경만)" : "");
      }
      host.onclick = null;
      host.onkeydown = null;
      paintTab();
      return;
    }
    if (state.module === "sales" && state.salesView === "weeks") {
      const board = ediWeekBoard();
      const products = filtered();
      const table = buildWeekExcelTable(board, products);
      host.replaceChildren(table);
      const meta = document.querySelector(".list-pane .cap-meta, .audit-pane .cap-meta");
      if (meta) {
        meta.textContent = "품번 " + products.length + " · 주차 " + board.weeks.length;
      }
      host.onclick = null;
      host.onkeydown = null;
      paintTab();
      return;
    }
    const rows = sortRows(filtered());
    const columns = listColumns();
    const table = gridTable(columns, rows, true);
    if (state.module === "vendors") table.style.minWidth = "880px";
    host.replaceChildren(table);
    const meta = document.querySelector(".list-pane .cap-meta, .audit-pane .cap-meta");
    if (meta) {
      meta.textContent = rows.length + "건";
    }
    const body = host.querySelector("tbody");
    body.addEventListener("click", (event) => {
      const tr = event.target.closest("tr[data-id]");
      if (!tr) return;
      choose(tr.dataset.id, false);
      host.focus();
    });
    host.onkeydown = (event) => {
      if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
      if (event.target.closest("input, select")) return;
      event.preventDefault();
      move(event.key === "ArrowDown" ? 1 : -1);
    };
    paintTab();
  }

  function paintDetail() {
    const paneNode = $("composite").querySelector(".detail-pane");
    if (!paneNode) return;
    const form = paneNode.querySelector(".form");
    const lines = paneNode.querySelector(".line-scroll");
    const record = selectedRecord();
    form.classList.toggle("req-form", isReqModule());
    form.replaceChildren();
    if (!record) {
      lines.replaceChildren(el("div", { class: "empty" }, "선택된 자료가 없습니다."));
      return;
    }
    if (isReqModule()) {
      paintRequisitionDetail(record, form, lines);
      return;
    }
    headerFields(record).forEach((row) => {
      row.forEach((field) => {
        form.append(el("div", { class: "lab" }, field.label));
        const editable = field.edit && canEdit(record);
        const wrap = el("div", { class: "val" + (field.span ? " span" : "") + (field.spanRest ? " span-rest" : "") + (editable || field.file || field.attachment ? " edit" : "") });
        let input;
        if (field.file) {
          input = el("input", {
            type: "file",
            accept: state.module === "sales" && state.salesView === "orders"
              ? ".pdf,application/pdf"
              : ".pdf,.png,.jpg,.jpeg,.gif,.webp,.doc,.docx,.hwp,application/pdf,image/*"
          });
          input.addEventListener("change", () => {
            record._file = input.files && input.files[0] ? input.files[0] : null;
          });
        } else if (field.attachment) {
          input = attachmentLink(record);
        } else if (field.lookup === "item" && editable) {
          input = fieldItemLookup(record, field);
        } else if (field.lookup === "vendor" && editable) {
          input = fieldVendorLookup(record, field);
        } else if (field.lookup === "project" && editable) {
          input = fieldProjectLookup(record, field);
        } else if (field.options && editable) {
          input = fieldSelect(record, field);
        } else {
          input = el("input", fieldInputAttrs(record, field, editable));
          if (editable) {
            if (field.biz) bindBizNoInput(input, record);
            input.addEventListener("input", () => {
              if (field.biz) applyBizNoInput(input, record);
              else record[field.key] = input.value;
              if (state.module === "accounts" && field.key === "username" && !record.draft) {
                state.selectedId = record.username;
              }
              syncListRow(record);
              paintTab();
              renderStatus();
            });
          }
        }
        wrap.append(input);
        form.append(wrap);
      });
    });
    const lineRows = lineRecords(record);
    const lineCols = lineColumns(record);
    const lineTable = gridTable(lineCols, lineRows, false);
    lines.replaceChildren(lineTable);
    lines.querySelectorAll(".cell-input").forEach((input) => {
      input.addEventListener("input", () => {
        const line = lineRows[Number(input.dataset.index)];
        const key = input.dataset.key;
        line[key] = key === "qty" || key === "qty_per" || key === "price" || key === "request" ? Number(input.value || 0) : input.value;
        if (state.module === "products" && state.productView === "bom" && key === "code") {
          const item = data.items.find((row) => !row.draft && normalizeItemCode(row.code) === normalizeItemCode(input.value));
          if (item) {
            line.name = item.name;
            line.unit = item.unit || "EA";
            paintDetail();
          }
        }
        if (state.module === "orders") {
          const amountCell = input.closest("tr").querySelector("[data-amount]");
          if (amountCell) amountCell.textContent = money(lineAmount(line));
          updateOrderFoot(lines, record);
          syncListRow(record);
        }
        renderStatus();
      });
    });
    const meta = paneNode.querySelector(".detail-lines .cap-meta");
    if (meta) meta.textContent = state.module === "orders" ? "부가세 별도" : lineRows.length + "건";
  }

  function choose(id, repaintList) {
    if (state.module === "orders") discardOrderDrafts();
    if (state.module === "prices") discardPriceDrafts();
    if (state.module === "sales" && state.salesView === "orders") discardSalesOrderDrafts(id);
    state.selectedId = id;
    if (repaintList) paintList();
    else markSelected();
    paintDetail();
    renderCommand();
    paintTab();
    renderStatus();
    const selected = $("composite").querySelector("tr.is-selected");
    if (selected) selected.scrollIntoView({ block: "nearest" });
  }

  function move(step) {
    const rows = sortRows(filtered());
    const index = rows.findIndex((row) => rowId(row) === state.selectedId);
    const next = rows[index + step];
    if (!next) return;
    choose(rowId(next), false);
  }

  function markSelected() {
    $("composite").querySelectorAll("tbody tr[data-id]").forEach((tr) => {
      tr.classList.toggle("is-selected", tr.dataset.id === state.selectedId);
      tr.setAttribute("aria-selected", tr.dataset.id === state.selectedId ? "true" : "false");
    });
  }

  function gridTable(columns, rows, selectable) {
    const table = el("table", { class: "grid" });
    const colgroup = el("colgroup");
    columns.forEach((column) => colgroup.append(el("col", column.width ? { style: "width:" + column.width } : {})));
    const head = el("thead");
    const headRow = el("tr");
    columns.forEach((column) => {
      const sorted = state.sortKey === column.key;
      const th = el("th", {
        class: column.align === "num" ? "num" : "",
        "aria-sort": sorted ? (state.sortDir === "asc" ? "ascending" : "descending") : "none"
      });
      if (column.sort === false || !selectable) {
        th.textContent = column.label;
      } else {
        th.append(el("button", {
          type: "button",
          onclick: () => {
            if (state.sortKey === column.key) state.sortDir = state.sortDir === "asc" ? "desc" : "asc";
            else {
              state.sortKey = column.key;
              state.sortDir = "asc";
            }
            paintList();
          }
        }, column.label, sorted ? el("span", { class: "mark-sort" }, state.sortDir === "asc" ? "▲" : "▼") : null));
      }
      if (column.align === "num" && !selectable) th.classList.add("num");
      headRow.append(th);
    });
    head.append(headRow);
    const body = el("tbody");
    if (!rows.length) {
      body.append(el("tr", {}, el("td", { class: "empty", colspan: String(columns.length) }, "조회 결과가 없습니다.")));
    }
    rows.forEach((row, index) => {
      const id = selectable ? rowId(row) : "";
      const tr = el("tr", selectable ? { "data-id": id, "aria-selected": id === state.selectedId ? "true" : "false" } : {});
      if (selectable && id === state.selectedId) tr.classList.add("is-selected");
      columns.forEach((column) => {
        const td = el("td", { class: column.align === "num" ? "num" : "" });
        const value = column.render ? column.render(row, index) : row[column.key];
        if (value && value.nodeType) td.append(value);
        else td.textContent = value == null || value === "" ? "" : String(value);
        tr.append(td);
      });
      body.append(tr);
    });
    table.append(colgroup, head, body);
    if (!selectable && state.module === "orders") {
      const record = selectedOrder();
      const foot = el("tfoot");
      const tr = el("tr");
      columns.forEach((column, index) => {
        const td = el("td", { class: column.align === "num" ? "num" : "", "data-foot": column.key || "" });
        if (index === 1) td.textContent = "합계";
        if (column.key === "qty") td.textContent = qty(record.lines.reduce((sum, line) => sum + Number(line.qty || 0), 0));
        if (column.key === "amount") td.textContent = money(orderAmount(record));
        tr.append(td);
      });
      foot.append(tr);
      table.append(foot);
    }
    return table;
  }

  function listColumns() {
    if (state.module === "orders") {
      const columns = [
        { key: "id", label: "문서번호", width: "118px" },
        { key: "date", label: "발주일", width: "92px" }
      ];
      if (!supplier) columns.push({ key: "vendor", label: "협력사" });
      columns.push(
        { key: "status", label: "상태", width: "68px", render: (row) => stateNode(row.status) },
        { key: "amount", label: "공급가액", width: "108px", align: "num", sort: true, render: (row) => money(orderAmount(row)) }
      );
      return columns;
    }
    if (state.module === "prices") {
      const columns = [
        { key: "code", label: "품목코드", width: "124px" },
        { key: "name", label: "품목명" }
      ];
      if (!supplier) columns.push({ key: "vendor", label: "협력사", width: "132px" });
      columns.push(
        { key: "price", label: "현재단가", width: "96px", align: "num", render: (row) => money(row.price) },
        { key: "from", label: "적용시작", width: "96px" },
        { key: "status", label: "상태", width: "84px", render: (row) => stateNode(row.status) }
      );
      return columns;
    }
    if (state.module === "items") {
      return [
        { key: "code", label: "품목코드", width: "124px" },
        { key: "name", label: "품목명" },
        { key: "spec", label: "규격", width: "140px" },
        { key: "unit", label: "단위", width: "56px" },
        { key: "group", label: "분류", width: "72px" },
        { key: "division", label: "구분", width: "110px" },
        { key: "department", label: "부서", width: "110px" },
        { key: "use", label: "사용", width: "64px", render: (row) => stateNode(row.use) }
      ];
    }
    if (state.module === "products") {
      return [
        { key: "code", label: "제품코드", width: "124px" },
        { key: "name", label: "제품명" },
        { key: "project", label: "프로젝트", width: "140px" },
        { key: "company", label: "회사", width: "150px" },
        { key: "unit", label: "단위", width: "56px" },
        {
          key: "bomLines",
          label: "BOM",
          width: "64px",
          align: "num",
          render: (row) => String(productBomLines(row).filter((line) => line.code).length || row.bomLines || 0)
        },
        { key: "use", label: "사용", width: "64px", render: (row) => stateNode(row.use) }
      ];
    }
    if (state.module === "sales") {
      if (state.salesView === "weeks") {
        const weeks = ediWeekBoard().weeks;
        const cols = [
          { key: "part_number", label: "품번", width: "110px" },
          { key: "part_name", label: "품명", width: "160px" },
          { key: "ship_to_name", label: "입고처", width: "180px" },
          { key: "company", label: "회사", width: "120px" }
        ];
        weeks.forEach((week) => {
          cols.push({
            key: "w:" + week,
            label: week,
            width: "72px",
            align: "num",
            render: (row) => {
              const cell = row.weekQty && row.weekQty[week];
              if (!cell || !cell.qty) return "";
              return qty(cell.qty);
            }
          });
        });
        return cols;
      }
      if (state.salesView === "compare") {
        return [
          { key: "week_start", label: "Week", width: "90px" },
          { key: "note", label: "안내", render: () => "엑셀 양식(주차 행 · 제품별 전주/이번주/차이)으로 표시됩니다." }
        ];
      }
      if (state.salesView === "orders") {
        return [
          {
            key: "doc_no",
            label: "문서번호",
            width: "120px",
            render: (row) => (row.draft ? "신규" : (row.doc_no || ""))
          },
          { key: "ship_to_code", label: "입고처", width: "90px" },
          { key: "ship_to_address", label: "Address" },
          { key: "part_count", label: "품번(개수)", width: "88px", align: "num" },
          { key: "line_count", label: "라인", width: "56px", align: "num" },
          { key: "release_date", label: "Release", width: "90px" },
          { key: "company", label: "회사", width: "140px" }
        ];
      }
      if (state.salesView === "projects") {
        return [
          { key: "code", label: "코드", width: "100px" },
          { key: "name", label: "프로젝트명" },
          { key: "company", label: "회사", width: "160px" },
          { key: "use", label: "사용", width: "64px", render: (row) => stateNode(row.use) }
        ];
      }
      if (state.salesView === "revisions") {
        return [
          { key: "code", label: "설변코드", width: "110px" },
          { key: "name", label: "제품명", width: "140px" },
          { key: "prev_code", label: "원제품", width: "110px" },
          {
            key: "lineage",
            label: "계보",
            render: (row) => (Array.isArray(row.lineage) ? row.lineage.join(" → ") : (row.prev_code ? row.prev_code + " → " + row.code : row.code || ""))
          },
          { key: "project", label: "프로젝트", width: "140px" },
          { key: "company", label: "회사", width: "140px" },
          { key: "use", label: "사용", width: "64px", render: (row) => stateNode(row.use) }
        ];
      }
      return [
        { key: "code", label: "Code", width: "120px" },
        { key: "address", label: "Address" },
        { key: "company", label: "회사", width: "160px" },
        { key: "loc_type", label: "유형", width: "90px" },
        { key: "use", label: "사용", width: "64px", render: (row) => stateNode(row.use) }
      ];
    }
    if (state.module === "vendors") {
      return [
        { key: "code", label: "협력사코드", width: "100px" },
        { key: "name", label: "협력사명", width: "210px" },
        { key: "bizNo", label: "사업자번호", width: "118px" },
        { key: "contact", label: "담당자", width: "84px" },
        { key: "title", label: "직위", width: "64px" },
        { key: "contactPhone", label: "담당자전화", width: "118px" },
        { key: "use", label: "사용", width: "60px", render: (row) => stateNode(row.use) },
        { key: "auth", label: "인증유무", width: "70px", render: (row) => stateNode(row.auth || "미인증") },
        { key: "groups", label: "분류", width: "120px", render: (row) => vendorClassText(row) }
      ];
    }
    if (isReqModule()) {
      return [
        { key: "id", label: "문서번호", width: "130px" },
        { key: "requestDate", label: "청구일", width: "92px" },
        { key: "company", label: "회사", width: "160px" },
        { key: "department", label: "부서", width: "120px" },
        { key: "status", label: "상태", width: "72px", render: (row) => stateNode(row.status) },
        { key: "writer", label: "담당", width: "80px" }
      ];
    }
    if (state.module === "accounts") {
      return [
        { key: "username", label: "아이디", width: "120px" },
        { key: "name", label: "이름" },
        { key: "group", label: "그룹", width: "72px", render: (row) => stateNode(row.group || "구매") },
        { key: "reqCompany", label: "청구회사", width: "150px" },
        { key: "reqDept", label: "청구부서", width: "110px" },
        { key: "role", label: "역할", width: "88px", render: (row) => stateNode(row.role) },
        { key: "use", label: "사용", width: "64px", render: (row) => stateNode(row.use) }
      ];
    }
    return [
      { key: "at", label: "일시", width: "140px" },
      { key: "user", label: "사용자", width: "120px" },
      { key: "action", label: "작업", width: "84px", render: (row) => stateNode(row.action) },
      { key: "target", label: "대상", width: "150px" },
      { key: "before", label: "이전", width: "100px" },
      { key: "after", label: "이후", width: "100px" },
      { key: "note", label: "내용" }
    ];
  }

  function lineColumns(record) {
    if (state.module === "orders") {
      const edit = record.status === "작성";
      return [
        { label: "No", width: "36px", align: "num", render: (_row, index) => String(index + 1) },
        { label: "품목코드", width: "140px", render: (row, index) => (edit ? lineItemLookup(record, row, index) : show(row.code)) },
        { label: "품목명", render: (row, index) => lineCell(row, index, "name", edit) },
        { label: "규격", width: "96px", render: (row, index) => lineCell(row, index, "spec", edit) },
        { label: "단위", width: "42px", render: (row, index) => lineCell(row, index, "unit", edit) },
        { key: "qty", label: "수량", width: "64px", align: "num", render: (row, index) => lineCell(row, index, "qty", edit, true) },
        {
          key: "price",
          label: "단가",
          width: "76px",
          align: "num",
          render: (row) => el("span", {}, row.price === "" || row.price == null ? "—" : money(row.price))
        },
        { key: "amount", label: "공급가액", width: "96px", align: "num", render: (row) => el("span", { "data-amount": "1" }, money(lineAmount(row))) }
      ];
    }
    if (state.module === "prices") {
      return [
        { label: "일자", width: "110px", render: (row) => row.date },
        { label: "구분", width: "84px", render: (row) => stateNode(row.type) },
        { label: "이전단가", width: "100px", align: "num", render: (row) => row.before === "" ? "" : money(row.before) },
        { label: "이후단가", width: "100px", align: "num", render: (row) => row.after === "" ? "" : money(row.after) },
        { label: "처리자", width: "120px", render: (row) => row.by },
        { label: "공문", width: "140px", render: (row) => historyAttachmentNode(record, row) },
        { label: "내용", render: (row) => row.note }
      ];
    }
    if (state.module === "vendors") {
      return [
        { label: "품목코드", width: "124px", render: (row) => row.code },
        { label: "품목명", render: (row) => row.name },
        { label: "계약단가", width: "100px", align: "num", render: (row) => money(row.price) },
        { label: "적용시작", width: "110px", render: (row) => row.from },
        { label: "상태", width: "84px", render: (row) => stateNode(row.status) }
      ];
    }
    if (state.module === "accounts") {
      return [{ label: "안내", render: (row) => row.note }];
    }
    if (state.module === "products") {
      if (state.productView === "bom") {
        const edit = !record.draft;
        return [
          { label: "No", width: "36px", align: "num", render: (_row, index) => String(index + 1) },
          { label: "자재코드", width: "140px", render: (row, index) => lineCell(row, index, "code", edit) },
          { label: "자재명", render: (row, index) => lineCell(row, index, "name", edit) },
          { label: "협력사", width: "140px", render: (row) => materialVendorName(row.code) },
          { label: "단위", width: "42px", render: (row) => row.unit || "EA" },
          {
            key: "qty_per",
            label: "소요량",
            width: "72px",
            align: "num",
            render: (row, index) => lineCell(row, index, "qty_per", edit, true)
          }
        ];
      }
      return [{ label: "안내", render: (row) => row.note }];
    }
    if (state.module === "sales") {
      if (state.salesView === "orders") {
        if (record.draft) return [{ label: "안내", render: (row) => row.note }];
        if (record._lineView === "changes") {
          return [
            { label: "구분", width: "84px", render: (row) => stateNode(row.change_type) },
            { label: "품번", width: "110px", render: (row) => row.part_number },
            { label: "주차", width: "90px", render: (row) => toMondayWeekStart(row.week_start) },
            { label: "이전수량", width: "90px", align: "num", render: (row) => row.before_qty == null ? "" : qty(row.before_qty) },
            { label: "이후수량", width: "90px", align: "num", render: (row) => row.after_qty == null ? "" : qty(row.after_qty) },
            { label: "이전구분", width: "90px", render: (row) => row.before_forecast || "" },
            { label: "이후구분", width: "90px", render: (row) => row.after_forecast || "" }
          ];
        }
        return [
          { label: "No", width: "36px", align: "num", render: (_row, index) => String(index + 1) },
          { label: "품번", width: "110px", render: (row) => row.part_number },
          { label: "품명", render: (row) => row.part_name || "" },
          { label: "PO", width: "100px", render: (row) => row.po_number || "" },
          { label: "주차시작", width: "90px", render: (row) => toMondayWeekStart(row.week_start) },
          { label: "구분", width: "84px", render: (row) => stateNode(row.forecast_type || "Planning") },
          { label: "수량", width: "84px", align: "num", render: (row) => qty(row.qty) }
        ];
      }
      return [{ label: "안내", render: (row) => row.note }];
    }
    return [
      { label: "협력사", render: (row) => row.vendor },
      { label: "계약단가", width: "100px", align: "num", render: (row) => money(row.price) },
      { label: "적용시작", width: "110px", render: (row) => row.from },
      { label: "적용종료", width: "110px", render: (row) => row.to || "—" },
      { label: "상태", width: "84px", render: (row) => stateNode(row.status) }
    ];
  }

  function headerFields(record) {
    if (state.module === "orders") {
      return [
        [
          { label: "문서번호", key: "id" },
          { label: "상태", key: "status" },
          { label: "발주일", key: "date", edit: true, date: true },
          { label: "납기일", key: "due", edit: true, date: true }
        ],
        [
          {
            label: "협력사",
            key: "vendor",
            edit: true,
            lookup: "vendor",
            after: (order) => {
              (order.lines || []).forEach((line) => {
                if (line.code) applyOrderLineItem(order, line);
              });
              paintDetail();
            }
          },
          { label: "담당", key: "buyer", edit: true },
          { label: "통화", key: "currency" },
          { label: "부가세", key: "vat" }
        ],
        [{ label: "비고", key: "note", edit: true, span: true }]
      ];
    }
    if (state.module === "prices") {
      const drafting = !!record.draft;
      const rows = [
        [
          { label: "단가번호", key: "id" },
          { label: "상태", key: "status" },
          { label: "적용시작", key: "from", edit: drafting, date: true },
          { label: "적용종료", key: "to", edit: drafting, date: true }
        ],
        [
          { label: "품목코드", key: "code", edit: drafting, lookup: "item" },
          { label: "품목명", key: "name" },
          { label: "규격", key: "spec" },
          { label: "단위", key: "unit" }
        ],
        [{ label: "협력사", key: "vendor", edit: drafting, options: vendorNames(record.vendor), allowEmpty: true, span: true }],
        [{ label: "계약단가", key: "price", edit: drafting, money: true, span: true }],
        [{ label: "비고", key: "note", edit: drafting, span: true }]
      ];
      if (!drafting) {
        const canRequest = supplier && record.status === "적용중";
        if (canRequest || record.request !== "" && record.request != null) {
          rows.push([{ label: "요청단가", key: "request", edit: canRequest, money: true, span: true }]);
        }
        if (canRequest) {
          rows.push([{ label: "공문첨부", key: "file", file: true, edit: true, span: true }]);
        }
        if (isBuyerApprover() && record.status === "검토완료") {
          rows.push([{ label: "결제공문", key: "file", file: true, edit: true, span: true }]);
        }
        if (record.attachment && record.attachment.name) {
          rows.push([{ label: "첨부공문", key: "attachment", attachment: true, span: true }]);
        }
      }
      return rows;
    }
    if (state.module === "vendors") {
      const groups = itemGroupNames();
      const shown = supplierGroupName(record);
      if (shown && !groups.includes(shown)) groups.unshift(shown);
      return [
        [
          { label: "협력사코드", key: "code", edit: !!record.draft },
          { label: "사용", key: "use" },
          { label: "사업자번호", key: "bizNo", edit: true, biz: true },
          { label: "전화", key: "phone", edit: true }
        ],
        [{ label: "협력사명", key: "name", edit: true, span: true }],
        [{
          label: "분류",
          key: "group",
          edit: true,
          options: groups,
          allowEmpty: true,
          selected: shown,
          after: (row) => assignVendorCode(row)
        }],
        [
          { label: "담당자", key: "contact", edit: true },
          { label: "직위", key: "title", edit: true },
          { label: "담당자전화번호", key: "contactPhone", edit: true, span: true }
        ],
        [{ label: "이메일", key: "email", edit: true, span: true }]
      ];
    }
    if (state.module === "accounts") {
      const rows = [
        [
          { label: "아이디", key: "username", edit: true },
          { label: "사용", key: "use", edit: !record.draft, options: ["사용", "중지"] },
          { label: "그룹", key: "group", edit: true, options: accountGroupNames() },
          { label: "역할", key: "role", edit: true, options: ["관리자", "담당", "승인자"] }
        ],
        [{ label: "이름", key: "name", edit: true, span: true }],
        [
          { label: "청구회사", key: "reqCompany", edit: true, options: ["전체", ...REQ_COMPANIES], allowEmpty: true, after: () => { record.reqDept = record.reqCompany === "전체" ? "전체" : ""; paintDetail(); } },
          { label: "청구부서", key: "reqDept", edit: true, options: reqDeptOptions(record.reqCompany), allowEmpty: true },
          { label: "비밀번호", key: "password", edit: true, spanRest: true }
        ]
      ];
      return rows;
    }
    if (state.module === "products") {
      const companies = data.companies.filter((row) => row.use !== "중지").map((row) => row.name);
      if (record.company && !companies.includes(record.company)) companies.unshift(record.company);
      const units = ITEM_UNITS.slice();
      if (record.unit && !units.includes(record.unit)) units.unshift(record.unit);
      return [
        [
          { label: "제품코드", key: "code", edit: !!record.draft },
          { label: "사용", key: "use" },
          { label: "단위", key: "unit", edit: true, options: units },
          { label: "회사", key: "company", edit: true, options: companies }
        ],
        [{ label: "제품명", key: "name", edit: true, span: true }],
        [{ label: "프로젝트", key: "project", edit: true, span: true, lookup: "project" }],
        [{ label: "원제품코드", key: "prev_code", edit: true, span: true }],
        [{
          label: "설변계보",
          span: true,
          render: (row) => (Array.isArray(row.lineage) && row.lineage.length ? row.lineage.join(" → ") : (row.prev_code ? row.prev_code + " → " + row.code : "—"))
        }],
        [{ label: "비고", key: "note", edit: true, span: true }]
      ];
    }
    if (state.module === "sales") {
      const companies = data.companies.filter((row) => row.use !== "중지").map((row) => row.name);
      if (record.company && !companies.includes(record.company)) companies.unshift(record.company);
      if (state.salesView === "orders") {
        if (record.draft) {
          return [
            [{ label: "PDF", key: "file", file: true, edit: true, span: true }],
            [{ label: "비고", key: "note", edit: true, span: true }]
          ];
        }
        return [
          [
            { label: "문서번호", key: "doc_no" },
            { label: "Release", key: "release_number" },
            { label: "일자", key: "release_date" },
            { label: "회사", key: "company" }
          ],
          [
            { label: "입고처", key: "ship_to_code" },
            { label: "Address", key: "ship_to_address", span: true }
          ],
          [
            { label: "Ship From", key: "ship_from_name", span: true }
          ],
          [
            { label: "Horizon", key: "horizon_from" },
            { label: "~", key: "horizon_to" },
            { label: "파일", key: "original_name", span: true }
          ],
          [{ label: "비고", key: "note", span: true }]
        ];
      }
      if (state.salesView === "projects") {
        return [
          [
            { label: "코드", key: "code", edit: !!record.draft },
            { label: "사용", key: "use" },
            { label: "회사", key: "company", edit: true, options: companies }
          ],
          [{ label: "프로젝트명", key: "name", edit: true, span: true }],
          [{ label: "비고", key: "note", edit: true, span: true }]
        ];
      }
      if (state.salesView === "revisions") {
        const productCodes = data.products
          .filter((row) => !row.draft && row.code && row.code !== record.code)
          .map((row) => row.code)
          .sort();
        const units = ITEM_UNITS.slice();
        if (record.unit && !units.includes(record.unit)) units.unshift(record.unit);
        return [
          [
            { label: "설변코드", key: "code", edit: !!record.draft },
            { label: "사용", key: "use" },
            { label: "단위", key: "unit", edit: true, options: units },
            { label: "회사", key: "company", edit: true, options: companies }
          ],
          [{ label: "제품명", key: "name", edit: true, span: true }],
          [{
            label: "원제품코드",
            key: "prev_code",
            edit: true,
            options: [""].concat(productCodes),
            allowEmpty: true,
            span: true,
            after: (row) => {
              const prev = data.products.find((item) => !item.draft && item.code === row.prev_code);
              if (!prev) return;
              if (!String(row.name || "").trim()) row.name = prev.name || "";
              if (!row.company) row.company = prev.company || "";
              if (!String(row.project || "").trim()) row.project = prev.project || "";
              if (!row.unit) row.unit = prev.unit || "EA";
              row.lineage = (prev.lineage || [prev.code]).concat([row.code || "(신규)"]);
              paintDetail();
              syncListRow(row);
            }
          }],
          [{ label: "프로젝트", key: "project", edit: true, span: true, lookup: "project" }],
          [{
            label: "BOM",
            span: true,
            render: () => "BOM이 비어 있을 때만 원제품 BOM을 자동 복사합니다. 기존 BOM은 유지합니다."
          }],
          [{
            label: "설변계보",
            span: true,
            render: (row) => (Array.isArray(row.lineage) && row.lineage.length ? row.lineage.join(" → ") : (row.prev_code ? row.prev_code + " → " + (row.code || "") : "—"))
          }],
          [{ label: "비고", key: "note", edit: true, span: true }]
        ];
      }
      return [
        [
          { label: "Code", key: "code", edit: !!record.draft },
          { label: "사용", key: "use" },
          { label: "유형", key: "loc_type", edit: true, options: ["Ship To", "Ship From", "Material Issuer", "Ordered By"] },
          { label: "회사", key: "company", edit: true, options: companies }
        ],
        [{ label: "Address", key: "address", edit: true, span: true }],
        [{ label: "비고", key: "note", edit: true, span: true }]
      ];
    }
    const units = ITEM_UNITS.slice();
    const groups = itemGroupNames();
    if (record.unit && !units.includes(record.unit)) units.unshift(record.unit);
    if (record.group && !groups.includes(record.group)) groups.unshift(record.group);
    return [
      [
        { label: "품목코드", key: "code", edit: !!record.draft },
        { label: "사용", key: "use" },
        { label: "단위", key: "unit", edit: true, options: units },
        { label: "분류", key: "group", edit: true, options: groups }
      ],
      [{ label: "품목명", key: "name", edit: true, span: true }],
      [{ label: "규격", key: "spec", edit: true, span: true }],
      [{ label: "구분", key: "division", edit: true, span: true }],
      [{ label: "부서", key: "department", edit: true, span: true }]
    ];
  }

  function discardPriceDrafts(exceptId) {
    data.prices = data.prices.filter((price) => !price.draft || price.id === exceptId);
  }

  function isDraftPriceSelected() {
    return state.module === "prices" && !!selectedPrice()?.draft;
  }

  function isDraftProductSelected() {
    return state.module === "products" && !!selectedProduct()?.draft;
  }

  function isDraftLocationSelected() {
    if (isMaterialsView() || isPsiView() || isSmdQualityView()) return false;
    if (state.module !== "sales" || state.salesView === "weeks" || state.salesView === "compare") return false;
    return !!(
      state.salesView === "orders" ? selectedSalesOrder()?.draft
        : state.salesView === "projects" ? selectedProject()?.draft
          : state.salesView === "revisions" ? selectedRevision()?.draft
            : selectedLocation()?.draft
    );
  }

  function isDraftSelected() {
    return isDraftOrderSelected() || isDraftPriceSelected() || isDraftProductSelected() || isDraftLocationSelected();
  }

  function newPrice() {
    const current = selectedPrice();
    if (current && current.draft && !current.code) {
      const input = $("composite").querySelector('[data-field="code"]');
      if (input) input.focus();
      return;
    }
    discardPriceDrafts();
    const price = {
      id: nextPriceId(),
      code: "",
      name: "",
      spec: "",
      unit: "",
      vendor: "",
      price: "",
      request: "",
      from: formatDate(new Date()),
      to: "",
      note: "",
      status: "작성",
      draft: true,
      history: []
    };
    data.prices.unshift(price);
    state.filters = {};
    renderCriteria();
    state.selectedId = price.id;
    renderWorkspace();
    toast("계약단가 등록을 열었습니다. 저장 전에는 목록에 나타나지 않습니다.");
    const input = $("composite").querySelector('[data-field="code"]');
    if (input) input.focus();
  }

  function savePrice() {
    const price = selectedPrice();
    if (!price || !price.draft) return;
    const item = data.items.find((row) => row.code === price.code);
    if (!price.code || !item) {
      toast("품목을 선택하세요.");
      return;
    }
    if (item.use !== "사용") {
      toast("사용 중인 품목만 계약단가를 등록할 수 있습니다.");
      return;
    }
    const vendor = String(price.vendor || "").trim();
    const supplier = data.vendors.find((row) => row.name === vendor && row.use === "사용" && !row.draft);
    if (!vendor || !supplier) {
      toast("사용 중인 협력사를 선택하세요.");
      return;
    }
    const amount = String(price.price == null ? "" : price.price).replace(/,/g, "").trim();
    if (!amount) {
      toast("계약단가를 입력하세요.");
      return;
    }
    if (!/^[0-9]+$/.test(amount) || Number(amount) <= 0) {
      toast("계약단가는 1원 이상의 정수로 입력하세요.");
      return;
    }
    if (!isIsoDate(price.from)) {
      toast("적용시작일을 입력하세요.");
      return;
    }
    if (price.to && !isIsoDate(price.to)) {
      toast("적용종료일을 입력하세요.");
      return;
    }
    if (price.to && price.to < price.from) {
      toast("적용종료일은 적용시작일 이후로 입력하세요.");
      return;
    }
    applyPriceItem(price);
    fetch(apiBase() + "/prices", {
      method: "POST",
      headers: authHeaders(true),
      body: JSON.stringify({
        code: price.code,
        vendor: vendor,
        price: Number(amount),
        from: price.from,
        to: price.to || "",
        note: String(price.note || "").trim()
      })
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "계약단가를 저장하지 못했습니다.");
        applySaved(price, body);
        toast("계약단가를 등록했습니다.");
      })
      .catch((error) => toast(error.message || "계약단가를 저장하지 못했습니다."));
  }

  function applyPriceItem(record) {
    const item = data.items.find((row) => row.code === record.code);
    record.name = item ? item.name : "";
    record.spec = item ? item.spec : "";
    record.unit = item ? item.unit : "";
  }

  function activeContractPrice(vendor, code) {
    if (!vendor || !code) return null;
    const row = data.prices.find(
      (price) =>
        !price.draft &&
        price.status === "적용중" &&
        price.vendor === vendor &&
        price.code === code
    );
    return row == null ? null : Number(row.price);
  }

  function applyOrderLineItem(order, line) {
    const item = data.items.find((row) => !row.draft && row.code === line.code);
    if (item) {
      line.name = item.name;
      line.spec = item.spec || "";
      line.unit = item.unit || "EA";
    } else if (!line.code) {
      line.name = "";
      line.spec = "";
      line.unit = "EA";
    }
    const contract = activeContractPrice(order.vendor, line.code);
    line.price = contract == null ? "" : contract;
  }

  function ensureOrderContractPrices(order) {
    if (!order.vendor) {
      toast("협력사를 선택하세요.");
      return false;
    }
    const lines = (order.lines || []).filter((line) => line.code || line.name || Number(line.qty) > 0);
    for (let index = 0; index < lines.length; index += 1) {
      const line = lines[index];
      if (!line.code) {
        toast((index + 1) + "행 품목코드를 선택하세요.");
        return false;
      }
      const contract = activeContractPrice(order.vendor, line.code);
      if (contract == null) {
        toast(line.code + "는 해당 협력사 적용중 계약단가가 없습니다.");
        return false;
      }
      line.price = contract;
    }
    return true;
  }

  function nextPriceId() {
    const nums = data.prices.map((price) => Number(String(price.id).replace(/\D/g, ""))).filter((num) => !Number.isNaN(num));
    return "PR-" + String(Math.max(0, ...nums) + 1);
  }

  function isIsoDate(value) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(String(value || ""))) return false;
    const parsed = new Date(value + "T00:00:00+09:00");
    return !Number.isNaN(parsed.getTime()) && formatDate(parsed) === value;
  }

  function newVendor() {
    const current = selectedVendor();
    if (current && current.draft && !String(current.group || "").trim()) {
      const input = $("composite").querySelector('[data-field="group"]');
      if (input) input.focus();
      return;
    }
    const vendor = {
      tempId: "VNEW-" + vendorSeq++,
      code: "",
      name: "",
      bizNo: "",
      contact: "",
      title: "",
      phone: "",
      contactPhone: "",
      email: "",
      group: "",
      use: "사용",
      auth: "미인증",
      draft: true
    };
    data.vendors.unshift(vendor);
    state.filters = {};
    renderCriteria();
    state.selectedId = vendor.tempId;
    renderWorkspace();
    toast("분류를 선택하면 협력사코드가 만들어집니다.");
    const input = $("composite").querySelector('[data-field="group"]');
    if (input) input.focus();
  }

  function vendorCodePrefix(group) {
    const name = String(group || "").trim();
    if (name === "치공구") return "T";
    if (name === "일반구매") return "V";
    if (name === "양산" || name === "양산품") return "P";
    return "";
  }

  function nextVendorCode(prefix, except) {
    const head = String(prefix || "").toUpperCase();
    let max = 0;
    const pattern = new RegExp("^" + head + "-(\\d+)$");
    data.vendors.forEach((vendor) => {
      if (vendor === except) return;
      const match = String(vendor.code || "").toUpperCase().match(pattern);
      if (match) max = Math.max(max, Number(match[1]));
    });
    return head + "-" + String(max + 1).padStart(4, "0");
  }

  function assignVendorCode(vendor) {
    if (!vendor || !vendor.draft) return;
    const prefix = vendorCodePrefix(vendor.group);
    if (!prefix) return;
    const current = String(vendor.code || "").toUpperCase();
    if (current.indexOf(prefix + "-") === 0) return;
    vendor.code = nextVendorCode(prefix, vendor);
    const input = $("composite").querySelector('[data-field="code"]');
    if (input) input.value = vendor.code;
    syncListRow(vendor);
  }

  function closeNotice() {
    noticeAction = null;
    const panel = $("notice");
    if (panel) panel.hidden = true;
    const cancel = $("notice-cancel");
    if (cancel) cancel.hidden = true;
    const button = $("notice-ok");
    if (button) {
      button.textContent = "확인";
      button.classList.remove("danger");
    }
  }

  function confirmNotice(message, onYes, okLabel) {
    const panel = $("notice");
    const text = $("notice-text");
    const button = $("notice-ok");
    const cancel = $("notice-cancel");
    if (!panel || !text) return;
    noticeAction = onYes;
    text.textContent = message;
    panel.hidden = false;
    if (cancel) cancel.hidden = false;
    if (button) {
      button.textContent = okLabel || "확인";
      button.classList.add("danger");
      button.focus();
    }
  }

  function resetVendorPassword() {
    const vendor = selectedVendor();
    if (!vendor || vendor.draft) return;
    const name = vendor.name || vendor.code;
    confirmNotice(
      name + " 비밀번호를 초기화하면 기존 로그인은 끊깁니다. 협력사는 다음에 로그인할 때 비밀번호를 다시 설정합니다.",
      () => {
        fetch(apiBase() + "/suppliers/" + encodeURIComponent(vendor.code) + "/password-reset", {
          method: "POST",
          headers: authHeaders(false)
        })
          .then(async (response) => {
            const body = await response.json().catch(() => ({}));
            if (!response.ok) throw new Error(body.message || "비밀번호를 초기화하지 못했습니다.");
            vendor.auth = "미인증";
            syncListRow(vendor);
            toast("비밀번호를 초기화했습니다. 협력사는 로그인할 때 비밀번호를 다시 설정합니다.");
          })
          .catch((error) => toast(error.message || "비밀번호를 초기화하지 못했습니다."));
      },
      "초기화"
    );
  }

  function accountGroupNames() {
    return ["ADMIN", "영업", "회계", "생산", "SMD", "구매", "구매청구"];
  }

  function reqDeptOptions(company) {
    if (company === "전체") return ["전체"];
    return (REQ_DEPARTMENTS[company] || []).slice();
  }

  function selectedRequisition() {
    return (data.requisitions || []).find((row) => rowId(row) === state.selectedId) || null;
  }

  function emptyReqLines() {
    return Array.from({ length: 10 }, () => ({ name: "", spec: "", purpose: "", qty: "", note: "" }));
  }

  function newRequisition() {
    const today = new Date();
    const iso = today.getFullYear() + "-" + String(today.getMonth() + 1).padStart(2, "0") + "-" + String(today.getDate()).padStart(2, "0");
    const row = {
      tempId: "new-req-" + Date.now(),
      id: "",
      company: isReqShared() ? "" : state.buyerCompany,
      department: isReqShared() ? "" : state.buyerDept,
      requestDate: iso,
      dueDate: "",
      status: "작성",
      writer: "",
      approver: "",
      rejectNote: "",
      purchaseNote: "",
      lines: emptyReqLines(),
      draft: true
    };
    data.requisitions.unshift(row);
    state.selectedId = row.tempId;
    renderWorkspace();
    toast("구매청구서 작성을 열었습니다.");
  }

  function requisitionPayload(row) {
    return {
      requestDate: row.requestDate || "",
      dueDate: row.dueDate || "",
      company: row.company || "",
      department: row.department || "",
      writer: String(row.writer || "").trim(),
      lines: (row.lines || []).map((line) => ({
        name: line.name || "",
        spec: line.spec || "",
        purpose: line.purpose || "",
        qty: Number(line.qty || 0),
        note: line.note || ""
      }))
    };
  }

  function applyRequisition(saved) {
    const current = selectedRequisition();
    if (current && current.draft) {
      const index = data.requisitions.indexOf(current);
      if (index >= 0) data.requisitions.splice(index, 1);
    }
    const existing = data.requisitions.find((row) => row.id === saved.id);
    if (existing) Object.assign(existing, saved, { draft: false });
    else data.requisitions.unshift(Object.assign({ draft: false }, saved));
    state.selectedId = saved.id;
    paintList();
    paintDetail();
    renderCommand();
    paintTab();
  }

  function requisitionRequest(path, method, body) {
    return fetch(apiBase() + path, {
      method: method,
      headers: authHeaders(!!body),
      body: body ? JSON.stringify(body) : undefined
    }).then(async (response) => {
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.message || "청구서를 처리하지 못했습니다.");
      if (payload.audit) data.audit.unshift(payload.audit);
      return payload.record || payload;
    });
  }

  function saveRequisition() {
    const row = selectedRequisition();
    if (!row) return;
    if (state.module === "reqbox" && isPurchaseViewer() && row.status === "부서승인") {
      requisitionRequest("/purchase-requests/" + encodeURIComponent(row.id) + "/purchase-note", "PATCH", { note: row.purchaseNote || "" })
        .then((saved) => {
          applyRequisition(saved);
          toast("구매확인란을 저장했습니다.");
        })
        .catch((error) => toast(error.message || "구매확인란을 저장하지 못했습니다."));
      return;
    }
    if (isReqShared() && (!String(row.company || "").trim() || !String(row.department || "").trim())) {
      toast("회사와 부서를 선택하세요.");
      return;
    }
    if (!String(row.writer || "").trim()) {
      toast("청구 담당 이름을 입력하세요.");
      return;
    }
    const creating = !!row.draft;
    const path = creating ? "/purchase-requests" : "/purchase-requests/" + encodeURIComponent(row.id);
    requisitionRequest(path, creating ? "POST" : "PATCH", requisitionPayload(row))
      .then((saved) => {
        applyRequisition(saved);
        toast("청구서를 저장했습니다.");
      })
      .catch((error) => toast(error.message || "청구서를 저장하지 못했습니다."));
  }

  function submitRequisition() {
    const row = selectedRequisition();
    if (!row || row.draft) {
      toast("저장한 뒤 결재요청하세요.");
      return;
    }
    if (!String(row.writer || "").trim()) {
      toast("청구 담당 이름을 입력하세요.");
      return;
    }
    requisitionRequest("/purchase-requests/" + encodeURIComponent(row.id), "PATCH", requisitionPayload(row))
      .then(() => requisitionRequest("/purchase-requests/" + encodeURIComponent(row.id) + "/submit", "POST"))
      .then((saved) => {
        applyRequisition(saved);
        toast("결재를 요청했습니다.");
      })
      .catch((error) => toast(error.message || "결재요청을 하지 못했습니다."));
  }

  function approveRequisition() {
    const row = selectedRequisition();
    if (!row) return;
    const name = String(row.approver || "").trim();
    if (!name) {
      toast("승인자 이름을 입력하세요.");
      return;
    }
    confirmNotice(row.id + " 청구서를 승인할까요?", () => {
      requisitionRequest("/purchase-requests/" + encodeURIComponent(row.id) + "/approve", "POST", { name: name })
        .then((saved) => {
          applyRequisition(saved);
          toast("청구서를 승인했습니다.");
        })
        .catch((error) => toast(error.message || "승인하지 못했습니다."));
    }, "승인");
  }

  function rejectRequisition() {
    const row = selectedRequisition();
    if (!row) return;
    const note = String(row.rejectNote || "").trim();
    if (!note) {
      toast("반려 사유를 입력하세요.");
      return;
    }
    confirmNotice(row.id + " 청구서를 반려할까요?", () => {
      requisitionRequest("/purchase-requests/" + encodeURIComponent(row.id) + "/reject", "POST", { note: note, name: String(row.approver || "").trim() })
        .then((saved) => {
          applyRequisition(saved);
          toast("청구서를 반려했습니다.");
        })
        .catch((error) => toast(error.message || "반려하지 못했습니다."));
    }, "반려");
  }

  function deleteRequisition() {
    const row = selectedRequisition();
    if (!row) return;
    if (row.draft) {
      data.requisitions = data.requisitions.filter((item) => item !== row);
      state.selectedId = firstId(filtered());
      renderWorkspace();
      return;
    }
    confirmNotice(row.id + " 청구서를 삭제할까요?", () => {
      requisitionRequest("/purchase-requests/" + encodeURIComponent(row.id), "DELETE")
        .then(() => {
          data.requisitions = data.requisitions.filter((item) => item.id !== row.id);
          state.selectedId = firstId(filtered());
          renderWorkspace();
          toast("청구서를 삭제했습니다.");
        })
        .catch((error) => toast(error.message || "청구서를 삭제하지 못했습니다."));
    }, "삭제");
  }

  function paintRequisitionDetail(record, form, linesHost) {
    const writerEdit = canEdit(record) && isReqOnly() && state.buyerRole === "buyer";
    const purchaseEdit = state.module === "reqbox" && isPurchaseViewer() && record.status === "부서승인";
    const approverEdit = isReqOnly() && state.buyerRole === "approver" && record.status === "결재중";
    const sheet = el("div", { class: "req-sheet" });
    sheet.append(el("h2", {}, "물품구매청구서"));
    const sign = el("table", { class: "req-sign" });
    sign.append(el("tr", {}, [
      el("th", { colspan: "2" }, "청구부서"),
      el("th", { colspan: "2" }, "구매부서")
    ]));
    sign.append(el("tr", {}, [
      el("th", {}, "담당"),
      el("th", {}, "승인"),
      el("th", {}, "담당"),
      el("th", {}, "승인")
    ]));
    const writerCell = el("td");
    if (writerEdit) {
      const writerInput = el("input", { value: record.writer || "", placeholder: "이름 입력", maxlength: "100" });
      writerInput.addEventListener("input", () => { record.writer = writerInput.value; });
      writerCell.append(writerInput);
    } else {
      writerCell.textContent = record.writer || "";
    }
    const approverCell = el("td");
    if (approverEdit) {
      const approverInput = el("input", { value: record.approver || "", placeholder: "이름 입력", maxlength: "100" });
      approverInput.addEventListener("input", () => { record.approver = approverInput.value; });
      approverCell.append(approverInput);
    } else {
      approverCell.textContent = record.status === "부서승인" || record.status === "반려" ? (record.approver || "") : "";
    }
    sign.append(el("tr", {}, [
      writerCell,
      approverCell,
      el("td", {}, ""),
      el("td", {}, record.status === "부서승인" ? "확인" : "")
    ]));
    const meta = el("table", { class: "req-meta" });
    const dateInput = (key, editable) => {
      if (!editable) return el("span", {}, record[key] || "");
      const input = el("input", { type: "date", value: record[key] || "" });
      input.addEventListener("input", () => { record[key] = input.value; });
      return input;
    };
    meta.append(el("tr", {}, [el("th", {}, "청구일"), el("td", {}, dateInput("requestDate", writerEdit)), el("th", {}, "납기일"), el("td", {}, dateInput("dueDate", writerEdit))]));
    if (writerEdit && isReqShared()) {
      const companySelect = el("select");
      companySelect.append(el("option", { value: "" }, "선택"));
      REQ_COMPANIES.forEach((name) => companySelect.append(el("option", { value: name, selected: record.company === name ? "selected" : null }, name)));
      companySelect.value = record.company || "";
      companySelect.addEventListener("change", () => {
        record.company = companySelect.value;
        record.department = "";
        paintDetail();
      });
      const deptSelect = el("select");
      deptSelect.append(el("option", { value: "" }, "선택"));
      reqDeptOptions(record.company).forEach((name) => deptSelect.append(el("option", { value: name, selected: record.department === name ? "selected" : null }, name)));
      deptSelect.value = record.department || "";
      deptSelect.addEventListener("change", () => { record.department = deptSelect.value; });
      meta.append(el("tr", {}, [el("th", {}, "회사"), el("td", {}, companySelect), el("th", {}, "부서"), el("td", {}, deptSelect)]));
    } else {
      meta.append(el("tr", {}, [el("th", {}, "부서명"), el("td", { colspan: "3" }, (record.company || "") + " / " + (record.department || ""))]));
    }
    meta.append(el("tr", {}, [el("th", {}, "문서번호"), el("td", {}, record.id || "저장 후 부여"), el("th", {}, "상태"), el("td", {}, record.status || "")]));
    sheet.append(sign, meta);
    form.append(sheet);

    const table = el("table", { class: "req-lines" });
    table.append(el("tr", {}, ["순번", "품명", "규격", "용도", "수량", "비고"].map((label) => el("th", {}, label))));
    const lineRows = record.lines && record.lines.length ? record.lines : emptyReqLines();
    record.lines = lineRows;
    while (record.lines.length < 10) record.lines.push({ name: "", spec: "", purpose: "", qty: "", note: "" });
    record.lines.slice(0, 10).forEach((line, index) => {
      const cells = [el("td", { class: "seq" }, String(index + 1))];
      ["name", "spec", "purpose", "qty", "note"].forEach((key) => {
        const td = el("td");
        if (writerEdit) {
          const input = el("input", { value: line[key] == null ? "" : String(line[key]) });
          input.addEventListener("input", () => { line[key] = input.value; });
          td.append(input);
        } else {
          td.textContent = line[key] == null || line[key] === "" ? "" : String(line[key]);
        }
        cells.push(td);
      });
      table.append(el("tr", {}, cells));
    });
    const noteBox = el("div", { class: "req-note" });
    noteBox.append(el("div", { class: "req-note-label" }, "비고(구매확인란)"));
    if (purchaseEdit) {
      const area = el("textarea", { rows: "3" });
      area.value = record.purchaseNote || "";
      area.addEventListener("input", () => { record.purchaseNote = area.value; });
      noteBox.append(area);
    } else {
      noteBox.append(el("div", { class: "req-note-body" }, record.purchaseNote || ""));
    }
    if (record.rejectNote) {
      noteBox.append(el("div", { class: "req-reject" }, "반려 사유: " + record.rejectNote));
    }
    if (approverEdit) {
      const reason = el("input", { placeholder: "반려 사유", value: record.rejectNote || "" });
      reason.addEventListener("input", () => { record.rejectNote = reason.value; });
      noteBox.append(reason);
    }
    linesHost.replaceChildren(table, noteBox);
  }

  function newAccount() {
    const account = {
      tempId: "new-account-" + Date.now(),
      username: "",
      name: "",
      group: "구매",
      reqCompany: "",
      reqDept: "",
      role: "담당",
      roleKey: "buyer",
      use: "사용",
      password: "",
      draft: true
    };
    data.accounts.unshift(account);
    state.filters = {};
    renderCriteria();
    state.selectedId = account.tempId;
    renderWorkspace();
    toast("계정 등록을 열었습니다. 아이디와 비밀번호를 입력한 뒤 저장하세요.");
    const input = $("composite").querySelector('[data-field="username"]');
    if (input) input.focus();
  }

  function saveAccount() {
    const account = selectedAccount();
    if (!account) return;
    const username = String(account.username || "").trim();
    if (!username) {
      toast("아이디를 입력하세요.");
      return;
    }
    if (!/^[A-Za-z0-9._-]{2,80}$/.test(username)) {
      toast("아이디는 영문·숫자·._- 만 2~80자로 입력하세요.");
      return;
    }
    if (data.accounts.some((other) => other !== account && String(other.username || "").toLowerCase() === username.toLowerCase())) {
      toast("이미 있는 아이디입니다.");
      return;
    }
    const name = String(account.name || "").trim();
    if (!name) {
      toast("이름을 입력하세요.");
      return;
    }
    if (account.role !== "관리자" && account.role !== "담당" && account.role !== "승인자") {
      toast("역할은 관리자, 담당 또는 승인자입니다.");
      return;
    }
    const group = String(account.group || "").trim() || "구매";
    if (accountGroupNames().indexOf(group) < 0) {
      toast("그룹은 ADMIN, 영업, 회계, 생산, SMD, 구매, 구매청구 중 하나여야 합니다.");
      return;
    }
    const reqCompany = String(account.reqCompany || "").trim();
    const reqDept = String(account.reqDept || "").trim();
    if ((reqCompany === "전체" || reqDept === "전체") && (reqCompany !== "전체" || reqDept !== "전체")) {
      toast("공통 계정은 청구회사와 청구부서를 모두 전체로 선택하세요.");
      return;
    }
    if ((reqCompany || reqDept) && reqDeptOptions(reqCompany).indexOf(reqDept) < 0) {
      toast("청구회사와 청구부서를 함께 선택하세요.");
      return;
    }
    const password = String(account.password || "");
    if (account.draft && password.length < 8) {
      toast("비밀번호는 8자 이상으로 입력하세요.");
      return;
    }
    if (!account.draft && password && password.length < 8) {
      toast("비밀번호는 8자 이상으로 입력하세요.");
      return;
    }
    const creating = !!account.draft;
    const payload = {
      username: username,
      name: name,
      group: group,
      reqCompany: String(account.reqCompany || "").trim(),
      reqDept: String(account.reqDept || "").trim(),
      role: account.role,
      use: account.use || "사용",
      password: password
    };
    const path = creating ? "/buyers" : "/buyers/" + encodeURIComponent(account.savedUsername || account.username);
    fetch(apiBase() + path, {
      method: creating ? "POST" : "PATCH",
      headers: authHeaders(true),
      body: JSON.stringify(payload)
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "계정을 저장하지 못했습니다.");
        const saved = body.record || body;
        Object.assign(account, saved);
        account.savedUsername = saved.username || account.username;
        account.draft = false;
        account.password = "";
        delete account.tempId;
        state.selectedId = account.username;
        if (body.audit) data.audit.unshift(body.audit);
        if (account.username === state.buyerUsername) {
          state.buyerName = saved.name || state.buyerName;
          state.buyerGroup = saved.group || state.buyerGroup || "구매";
          state.buyerRole = saved.roleKey || (saved.role === "관리자" ? "admin" : saved.role === "승인자" ? "approver" : "buyer");
          const nameNode = $("session-name");
          if (nameNode) nameNode.textContent = state.buyerName;
          const role = document.querySelector(".session-key");
          if (role) role.textContent = saved.role || buyerRoleLabel(state.buyerRole);
          const foot = document.querySelector(".nav-foot");
          if (foot) foot.textContent = buyerRoleFoot(state.buyerRole);
          syncAccountsNav();
        }
        paintList();
        paintDetail();
        renderCommand();
        renderStatus();
        toast(creating ? "계정을 등록했습니다." : "계정을 저장했습니다.");
      })
      .catch((error) => toast(error.message || "계정을 저장하지 못했습니다."));
  }

  function setAccountUse(use) {
    const account = selectedAccount();
    if (!account || account.draft) return;
    account.use = use;
    account.password = "";
    fetch(apiBase() + "/buyers/" + encodeURIComponent(account.savedUsername || account.username), {
      method: "PATCH",
      headers: authHeaders(true),
      body: JSON.stringify({
        username: account.savedUsername || account.username,
        name: account.name,
        role: account.role,
        use: use,
        password: ""
      })
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "사용 여부를 바꾸지 못했습니다.");
        Object.assign(account, body.record || body);
        account.savedUsername = account.username;
        account.password = "";
        if (body.audit) data.audit.unshift(body.audit);
        syncListRow(account);
        paintDetail();
        renderCommand();
        toast(use === "중지" ? "계정을 중지했습니다." : "계정을 사용으로 바꿨습니다.");
      })
      .catch((error) => {
        account.use = use === "중지" ? "사용" : "중지";
        toast(error.message || "사용 여부를 바꾸지 못했습니다.");
      });
  }

  function changeAccountPassword() {
    const account = selectedAccount();
    if (!account || account.draft) return;
    const password = String(account.password || "");
    if (password.length < 8) {
      toast("새 비밀번호를 8자 이상 입력한 뒤 비밀번호 변경을 누르세요.");
      const input = $("composite").querySelector('[data-field="password"]');
      if (input) input.focus();
      return;
    }
    fetch(apiBase() + "/buyers/" + encodeURIComponent(account.savedUsername || account.username) + "/password", {
      method: "POST",
      headers: authHeaders(true),
      body: JSON.stringify({ password: password })
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "비밀번호를 바꾸지 못했습니다.");
        account.password = "";
        if (body.audit) data.audit.unshift(body.audit);
        paintDetail();
        toast("비밀번호를 바꿨습니다. 해당 계정은 다시 로그인해야 할 수 있습니다.");
      })
      .catch((error) => toast(error.message || "비밀번호를 바꾸지 못했습니다."));
  }

  function saveVendor() {
    const vendor = selectedVendor();
    if (!vendor) return;
    const code = normalizeItemCode(vendor.code);
    if (!code) {
      toast("협력사코드를 입력하세요.");
      return;
    }
    if (code.length > 20 || !/^[A-Z0-9]+(?:-[A-Z0-9]+)*$/.test(code)) {
      toast("협력사코드는 영문 대문자, 숫자, 하이픈만 20자 이내로 입력하세요.");
      return;
    }
    if (data.vendors.some((other) => other !== vendor && normalizeItemCode(other.code) === code)) {
      toast("이미 있는 협력사코드입니다.");
      return;
    }
    const name = String(vendor.name || "").trim();
    if (!name) {
      toast("협력사명을 입력하세요.");
      return;
    }
    if (data.vendors.some((other) => other !== vendor && other.name === name)) {
      toast("이미 있는 협력사명입니다.");
      return;
    }
    const bizNo = normalizeBizNo(vendor.bizNo);
    if (bizNo == null) {
      toast("사업자번호는 10자리 숫자로 입력하세요.");
      return;
    }
    if (bizNo && data.vendors.some((other) => other !== vendor && other.bizNo === bizNo)) {
      toast("이미 있는 사업자번호입니다.");
      return;
    }
    const email = String(vendor.email || "").trim();
    if (email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      toast("이메일 형식을 확인하세요.");
      return;
    }
    const group = String(vendor.group || "").trim() || supplierGroupName(vendor);
    if (!group) {
      toast("분류를 선택하세요.");
      return;
    }
    const creating = !!vendor.draft;
    const prefix = vendorCodePrefix(group);
    if (creating && prefix && code.indexOf(prefix + "-") !== 0) {
      toast(group + " 분류의 협력사코드는 " + prefix + "로 시작합니다.");
      return;
    }
    const previous = vendor.savedName || "";
    vendor.contact = String(vendor.contact || "").trim();
    vendor.title = String(vendor.title || "").trim();
    vendor.phone = String(vendor.phone || "").trim();
    vendor.contactPhone = String(vendor.contactPhone || "").trim();
    vendor.email = email;
    const payload = {
      code: code,
      name: name,
      bizNo: bizNo,
      contact: vendor.contact,
      title: vendor.title,
      phone: vendor.phone,
      contactPhone: vendor.contactPhone,
      email: email,
      group: group,
      use: vendor.use || "사용"
    };
    const path = creating ? "/suppliers" : "/suppliers/" + encodeURIComponent(vendor.code);
    fetch(apiBase() + path, {
      method: creating ? "POST" : "PATCH",
      headers: authHeaders(true),
      body: JSON.stringify(payload)
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "협력사를 저장하지 못했습니다.");
        return body;
      })
      .then((saved) => {
        Object.assign(vendor, saved);
        vendor.savedName = saved.name;
        vendor.draft = false;
        delete vendor.tempId;
        state.selectedId = vendor.code;
        if (!creating && previous && previous !== saved.name) {
          data.orders.forEach((order) => {
            if (order.vendor === previous) order.vendor = saved.name;
          });
          data.prices.forEach((price) => {
            if (price.vendor === previous) price.vendor = saved.name;
          });
        }
        pushAudit(creating ? "등록" : "수정", vendor.code, previous, vendor.name, vendor.bizNo);
        paintList();
        paintDetail();
        toast(creating ? "협력사를 등록했습니다." : "협력사를 수정했습니다.");
      })
      .catch((error) => toast(error.message || "협력사를 저장하지 못했습니다."));
  }

  function setVendorUse(next) {
    const vendor = selectedVendor();
    if (!vendor || vendor.draft) return;
    if (vendor.use === next) return;
    const before = vendor.use;
    vendor.use = next;
    fetch(apiBase() + "/suppliers/" + encodeURIComponent(vendor.code), {
      method: "PATCH",
      headers: authHeaders(true),
      body: JSON.stringify({
        name: vendor.name,
        bizNo: vendor.bizNo || "",
        contact: vendor.contact || "",
        phone: vendor.phone || "",
        email: vendor.email || "",
        use: next
      })
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "사용 여부를 바꾸지 못했습니다.");
        return body;
      })
      .then((saved) => {
        Object.assign(vendor, saved);
        pushAudit(next === "중지" ? "사용중지" : "사용재개", vendor.code, before, next, vendor.name);
        const stillVisible = filtered().some((row) => row.code === vendor.code);
        if (!stillVisible) {
          state.selectedId = firstId(filtered());
          paintList();
          paintDetail();
        } else {
          syncListRow(vendor);
          paintDetail();
        }
        toast(next === "중지" ? "사용 중지로 바꿨습니다. 기존 발주와 단가는 유지됩니다." : "사용으로 바꿨습니다.");
      })
      .catch((error) => {
        vendor.use = before;
        paintDetail();
        toast(error.message || "사용 여부를 바꾸지 못했습니다.");
      });
  }

  function normalizeBizNo(value) {
    const digits = String(value || "").replace(/\D/g, "");
    if (!digits) return "";
    if (digits.length !== 10) return null;
    return formatBizNo(digits);
  }

  function formatBizNo(digits) {
    const value = String(digits || "").replace(/\D/g, "").slice(0, 10);
    if (value.length <= 3) return value;
    if (value.length <= 5) return value.slice(0, 3) + "-" + value.slice(3);
    return value.slice(0, 3) + "-" + value.slice(3, 5) + "-" + value.slice(5);
  }

  function bizNoCaret(formatted, digitCount) {
    if (digitCount <= 0) return 0;
    let seen = 0;
    for (let index = 0; index < formatted.length; index += 1) {
      if (/\d/.test(formatted.charAt(index))) {
        seen += 1;
        if (seen === digitCount) return index + 1;
      }
    }
    return formatted.length;
  }

  function applyBizNoInput(input, record) {
    const caretDigits = String(input.value).slice(0, input.selectionStart).replace(/\D/g, "").length;
    const formatted = formatBizNo(input.value);
    input.value = formatted;
    record.bizNo = formatted;
    const caret = bizNoCaret(formatted, caretDigits);
    input.setSelectionRange(caret, caret);
  }

  function bindBizNoInput(input, record) {
    input.addEventListener("keydown", (event) => {
      if (input.selectionStart !== input.selectionEnd) return;
      const pos = input.selectionStart;
      const hyphenBackspace = event.key === "Backspace" && pos > 0 && input.value.charAt(pos - 1) === "-";
      const hyphenDelete = event.key === "Delete" && input.value.charAt(pos) === "-";
      if (!hyphenBackspace && !hyphenDelete) return;
      event.preventDefault();
      const digits = input.value.replace(/\D/g, "");
      const digitIndex = input.value.slice(0, pos).replace(/\D/g, "").length;
      const removeAt = hyphenBackspace ? digitIndex - 1 : digitIndex;
      const next = digits.slice(0, removeAt) + digits.slice(removeAt + 1);
      const formatted = formatBizNo(next);
      input.value = formatted;
      record.bizNo = formatted;
      const caret = bizNoCaret(formatted, removeAt);
      input.setSelectionRange(caret, caret);
      syncListRow(record);
      paintTab();
      renderStatus();
    });
  }

  function vendorNames(current) {
    const names = data.vendors
      .filter((vendor) => vendor.use === "사용" && vendor.name && !vendor.draft)
      .map((vendor) => vendor.name)
      .sort();
    if (current && !names.includes(current)) names.unshift(current);
    return names;
  }

  function supplierGroupName(vendor) {
    const chosen = String((vendor && vendor.group) || "").trim();
    if (chosen) return chosen;
    const derived = vendorGroups(vendor);
    return derived.length === 1 ? derived[0] : "";
  }

  function vendorClassText(vendor) {
    const chosen = supplierGroupName(vendor);
    if (chosen) return chosen;
    return vendorGroups(vendor).join(", ");
  }

  function vendorGroups(vendor) {
    if (!vendor || !vendor.name) return [];
    const itemGroupByCode = new Map(data.items.map((item) => [item.code, item.group]));
    const groups = new Set();
    data.prices.forEach((price) => {
      if (price.draft || price.vendor !== vendor.name) return;
      const g = itemGroupByCode.get(price.code);
      if (g) groups.add(g);
    });
    return Array.from(groups).sort();
  }

  let groupModalBound = false;

  function openGroupManager() {
    const modal = $("group-modal");
    if (!modal) return;
    if (!groupModalBound) {
      groupModalBound = true;
      const closeBtn = $("group-modal-close");
      if (closeBtn) closeBtn.addEventListener("click", closeGroupManager);
      modal.addEventListener("click", (event) => {
        if (event.target === modal) closeGroupManager();
      });
      const form = $("group-add-form");
      if (form) {
        form.addEventListener("submit", (event) => {
          event.preventDefault();
          addItemGroup();
        });
      }
    }
    modal.hidden = false;
    renderGroupManager();
    fetchList("/item-groups").then((rows) => {
      if (rows.length) {
        data.itemGroups = rows;
        renderGroupManager();
      }
    });
    const input = $("group-add-input");
    if (input) {
      input.value = "";
      input.focus();
    }
  }

  function closeGroupManager() {
    const modal = $("group-modal");
    if (modal) modal.hidden = true;
  }

  function refreshGroupViews() {
    renderGroupManager();
    if (state.module === "items") {
      renderCriteria();
      paintList();
      paintDetail();
    }
  }

  function renderGroupManager() {
    const host = $("group-list");
    if (!host) return;
    host.replaceChildren();
    data.itemGroups.forEach((group) => {
      const input = el("input", { type: "text", maxlength: "20", value: group.name });
      const saveBtn = el("button", { type: "button", class: "btn" }, "저장");
      const delBtn = el("button", { type: "button", class: "btn danger" }, "삭제");
      saveBtn.addEventListener("click", () => renameItemGroup(group, input.value));
      input.addEventListener("keydown", (event) => {
        if (event.key === "Enter") {
          event.preventDefault();
          renameItemGroup(group, input.value);
        }
      });
      delBtn.addEventListener("click", () => deleteItemGroup(group));
      host.append(el("div", { class: "group-row" }, input, saveBtn, delBtn));
    });
  }

  function addItemGroup() {
    const input = $("group-add-input");
    const name = String(input ? input.value : "").trim();
    if (!name) {
      toast("추가할 분류명을 입력하세요.");
      if (input) input.focus();
      return;
    }
    fetch(apiBase() + "/item-groups", {
      method: "POST",
      headers: authHeaders(true),
      body: JSON.stringify({ name })
    })
      .then(async (response) => {
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(payload.message || "분류를 추가하지 못했습니다.");
        if (payload.record) data.itemGroups.push(payload.record);
        if (payload.audit) data.audit.unshift(payload.audit);
        if (input) input.value = "";
        refreshGroupViews();
        toast("분류를 추가했습니다.");
      })
      .catch((error) => toast(error.message || "분류를 추가하지 못했습니다."));
  }

  function renameItemGroup(group, nextName) {
    const name = String(nextName || "").trim();
    if (!name) {
      toast("분류명을 입력하세요.");
      return;
    }
    if (name === group.name) {
      toast("변경된 내용이 없습니다.");
      return;
    }
    fetch(apiBase() + "/item-groups/" + encodeURIComponent(group.id), {
      method: "PATCH",
      headers: authHeaders(true),
      body: JSON.stringify({ name })
    })
      .then(async (response) => {
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(payload.message || "분류를 수정하지 못했습니다.");
        const oldName = group.name;
        group.name = payload.record ? payload.record.name : name;
        data.items.forEach((item) => {
          if (item.group === oldName) item.group = group.name;
        });
        if (state.filters.group === oldName) state.filters.group = group.name;
        if (payload.audit) data.audit.unshift(payload.audit);
        refreshGroupViews();
        toast("분류명을 수정했습니다.");
      })
      .catch((error) => toast(error.message || "분류를 수정하지 못했습니다."));
  }

  function deleteItemGroup(group) {
    confirmNotice("'" + group.name + "' 분류를 삭제할까요?", () => {
      fetch(apiBase() + "/item-groups/" + encodeURIComponent(group.id), {
        method: "DELETE",
        headers: authHeaders(false)
      })
        .then(async (response) => {
          const payload = await response.json().catch(() => ({}));
          if (!response.ok) throw new Error(payload.message || "분류를 삭제하지 못했습니다.");
          data.itemGroups = data.itemGroups.filter((row) => row.id !== group.id);
          if (state.filters.group === group.name) delete state.filters.group;
          if (payload.audit) data.audit.unshift(payload.audit);
          refreshGroupViews();
          toast("분류를 삭제했습니다.");
        })
        .catch((error) => toast(error.message || "분류를 삭제하지 못했습니다."));
    }, "삭제");
  }

  function newItem() {
    const current = selectedItem();
    if (current && current.draft && !String(current.code || "").trim()) {
      const input = $("composite").querySelector('[data-field="code"]');
      if (input) input.focus();
      return;
    }
    const item = {
      tempId: "NEW-" + itemSeq++,
      code: "",
      name: "",
      spec: "",
      unit: "EA",
      group: itemGroupNames()[0] || "일반구매",
      division: "",
      department: "",
      use: "사용",
      draft: true
    };
    data.items.unshift(item);
    state.filters = {};
    renderCriteria();
    state.selectedId = item.tempId;
    renderWorkspace();
    toast("품목 등록을 열었습니다. 코드를 입력한 뒤 저장하세요.");
    const input = $("composite").querySelector('[data-field="code"]');
    if (input) input.focus();
  }

  function saveItem() {
    const item = selectedItem();
    if (!item) return;
    const code = normalizeItemCode(item.code);
    if (!code) {
      toast("품목코드를 입력하세요.");
      return;
    }
    if (code.length > 20 || !/^[A-Z0-9]+(?:-[A-Z0-9]+)*$/.test(code)) {
      toast("품목코드는 영문 대문자, 숫자, 하이픈만 20자 이내로 입력하세요.");
      return;
    }
    const duplicate = data.items.some((other) => other !== item && normalizeItemCode(other.code) === code);
    if (duplicate) {
      toast("이미 있는 품목코드입니다.");
      return;
    }
    const name = String(item.name || "").trim();
    if (!name) {
      toast("품명을 입력하세요.");
      return;
    }
    if (!item.unit) {
      toast("단위를 선택하세요.");
      return;
    }
    const creating = !!item.draft;
    const payload = {
      code: code,
      name: name,
      spec: String(item.spec || "").trim(),
      unit: item.unit,
      group: item.group,
      division: String(item.division || "").trim(),
      department: String(item.department || "").trim(),
      use: item.use || "사용"
    };
    const path = creating ? "/items" : "/items/" + encodeURIComponent(item.code);
    fetch(apiBase() + path, {
      method: creating ? "POST" : "PATCH",
      headers: authHeaders(true),
      body: JSON.stringify(payload)
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "품목을 저장하지 못했습니다.");
        applySaved(item, body);
        toast(creating ? "품목을 등록했습니다." : "품목을 수정했습니다.");
      })
      .catch((error) => toast(error.message || "품목을 저장하지 못했습니다."));
  }

  function setItemUse(next) {
    const item = selectedItem();
    if (!item || item.draft) return;
    const before = item.use;
    if (before === next) return;
    fetch(apiBase() + "/items/" + encodeURIComponent(item.code), {
      method: "PATCH",
      headers: authHeaders(true),
      body: JSON.stringify({
        name: item.name,
        spec: item.spec || "",
        unit: item.unit,
        group: item.group,
        division: String(item.division || "").trim(),
        department: String(item.department || "").trim(),
        use: next
      })
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "사용 여부를 바꾸지 못했습니다.");
        applySaved(item, body);
        const stillVisible = filtered().some((row) => row.code === item.code);
        if (!stillVisible) {
          state.selectedId = firstId(filtered());
          paintList();
          paintDetail();
        }
        toast(next === "중지" ? "사용 중지로 바꿨습니다. 기존 발주와 단가는 유지됩니다." : "사용으로 바꿨습니다.");
      })
      .catch((error) => toast(error.message || "사용 여부를 바꾸지 못했습니다."));
  }

  function newProduct() {
    const current = selectedProduct();
    if (current && current.draft && !String(current.code || "").trim()) {
      const input = $("composite").querySelector('[data-field="code"]');
      if (input) input.focus();
      return;
    }
    const defaultCompany = (data.companies.find((row) => row.code === "GST") || data.companies[0] || {}).name || "(주)지에스테크";
    const product = {
      tempId: "PNEW-" + productSeq++,
      code: "",
      name: "",
      company: defaultCompany,
      project: "",
      prev_code: "",
      lineage: [],
      unit: "EA",
      note: "",
      use: "사용",
      draft: true
    };
    data.products.unshift(product);
    state.filters = {};
    renderCriteria();
    state.selectedId = product.tempId;
    renderWorkspace();
    toast("제품 등록을 열었습니다. 코드와 소속 회사를 입력한 뒤 저장하세요.");
    const input = $("composite").querySelector('[data-field="code"]');
    if (input) input.focus();
  }

  function saveProduct() {
    const product = selectedProduct();
    if (!product) return;
    const code = normalizeItemCode(product.code);
    if (!code) {
      toast("제품코드를 입력하세요.");
      return;
    }
    if (code.length > 20 || !/^[A-Z0-9]+(?:-[A-Z0-9]+)*$/.test(code)) {
      toast("제품코드는 영문 대문자, 숫자, 하이픈만 20자 이내로 입력하세요.");
      return;
    }
    if (data.products.some((other) => other !== product && normalizeItemCode(other.code) === code)) {
      toast("이미 있는 제품코드입니다.");
      return;
    }
    const name = String(product.name || "").trim();
    if (!name) {
      toast("제품명을 입력하세요.");
      return;
    }
    if (!product.company) {
      toast("소속 회사를 선택하세요.");
      return;
    }
    const creating = !!product.draft;
    const payload = {
      code: code,
      name: name,
      company: product.company,
      project: String(product.project || "").trim(),
      prev_code: String(product.prev_code || "").trim().toUpperCase(),
      unit: product.unit || "EA",
      note: String(product.note || "").trim(),
      use: product.use || "사용"
    };
    const path = creating ? "/products" : "/products/" + encodeURIComponent(product.code);
    fetch(apiBase() + path, {
      method: creating ? "POST" : "PATCH",
      headers: authHeaders(true),
      body: JSON.stringify(payload)
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "제품을 저장하지 못했습니다.");
        applySaved(product, body);
        toast(creating ? "제품을 등록했습니다." : "제품을 수정했습니다.");
      })
      .catch((error) => toast(error.message || "제품을 저장하지 못했습니다."));
  }

  function materialVendorName(code) {
    const key = normalizeItemCode(code);
    if (!key) return "";
    const ranks = { "적용중": 0, "검토완료": 1, "승인대기": 2, "작성": 3 };
    const matches = (data.prices || []).filter((price) =>
      !price.draft &&
      normalizeItemCode(price.code) === key &&
      Object.prototype.hasOwnProperty.call(ranks, price.status)
    );
    matches.sort((a, b) => {
      const rank = ranks[a.status] - ranks[b.status];
      if (rank) return rank;
      return String(b.from || "").localeCompare(String(a.from || ""));
    });
    return matches.length ? (matches[0].vendor || "") : "";
  }

  function productBomLines(product) {
    if (!product) return [];
    if (!product._bomLines) {
      const saved = data.boms[product.code];
      product._bomLines = saved && saved.lines
        ? saved.lines.map((line) => ({
            code: line.code || "",
            name: line.name || "",
            unit: line.unit || "EA",
            qty_per: Number(line.qty_per || 0),
            note: line.note || ""
          }))
        : [];
      product.bomNote = (saved && saved.note) || product.bomNote || "";
    }
    return product._bomLines;
  }

  function setProductView(view) {
    state.productView = view === "bom" ? "bom" : "info";
    const product = selectedProduct();
    if (state.productView === "bom" && product && !product.draft) {
      delete product._bomLines;
      productBomLines(product);
    }
    syncNavTree();
    renderCommand();
    paintDetail();
    paintTab();
    renderStatus();
  }

  function addProductBomLine() {
    const product = selectedProduct();
    if (!product || product.draft || state.productView !== "bom") return;
    productBomLines(product).push({ code: "", name: "", unit: "EA", qty_per: 1, note: "" });
    paintDetail();
    renderCommand();
    const input = $("composite").querySelector('.detail-pane .line-scroll input[data-key="code"]:last-of-type');
    if (input) input.focus();
  }

  function saveProductBom() {
    const product = selectedProduct();
    if (!product || product.draft) {
      toast("제품을 먼저 저장하세요.");
      return;
    }
    const lines = productBomLines(product)
      .filter((line) => line.code || Number(line.qty_per) > 0)
      .map((line) => ({
        code: normalizeItemCode(line.code),
        qty_per: Number(line.qty_per || 0),
        note: line.note || ""
      }));
    for (let index = 0; index < lines.length; index += 1) {
      if (!lines[index].code) {
        toast((index + 1) + "행 자재코드를 입력하세요.");
        return;
      }
      if (!(lines[index].qty_per > 0)) {
        toast(lines[index].code + " 소요량을 입력하세요.");
        return;
      }
    }
    fetch(apiBase() + "/products/" + encodeURIComponent(product.code) + "/bom", {
      method: "PUT",
      headers: authHeaders(true),
      body: JSON.stringify({ note: product.bomNote || "", lines: lines })
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "BOM을 저장하지 못했습니다.");
        const record = body.record || body;
        data.boms[product.code] = record;
        delete product._bomLines;
        product.bomLines = (record.lines || []).length;
        productBomLines(product);
        if (body.audit) data.audit.unshift(body.audit);
        paintList();
        paintDetail();
        renderCommand();
        renderStatus();
        toast("BOM을 저장했습니다. 자재 " + (record.lines || []).length + "건");
      })
      .catch((error) => toast(error.message || "BOM을 저장하지 못했습니다."));
  }

  function deleteProductBom() {
    const product = selectedProduct();
    if (!product || product.draft) return;
    confirmNotice("제품 " + product.code + " 의 BOM을 삭제할까요?", () => {
      fetch(apiBase() + "/products/" + encodeURIComponent(product.code) + "/bom", {
        method: "DELETE",
        headers: authHeaders(false)
      })
        .then(async (response) => {
          const body = await response.json().catch(() => ({}));
          if (!response.ok) throw new Error(body.message || "BOM을 삭제하지 못했습니다.");
          delete data.boms[product.code];
          product._bomLines = [];
          product.bomLines = 0;
          if (body.audit) data.audit.unshift(body.audit);
          paintList();
          paintDetail();
          renderCommand();
          toast("BOM을 삭제했습니다.");
        })
        .catch((error) => toast(error.message || "BOM을 삭제하지 못했습니다."));
    }, "삭제");
  }

  function setProductUse(next) {
    const product = selectedProduct();
    if (!product || product.draft) return;
    if (product.use === next) return;
    fetch(apiBase() + "/products/" + encodeURIComponent(product.code), {
      method: "PATCH",
      headers: authHeaders(true),
      body: JSON.stringify({
        name: product.name,
        company: product.company,
        project: product.project || "",
        unit: product.unit || "EA",
        note: product.note || "",
        use: next
      })
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "사용 여부를 바꾸지 못했습니다.");
        applySaved(product, body);
        const stillVisible = filtered().some((row) => row.code === product.code);
        if (!stillVisible) {
          state.selectedId = firstId(filtered());
          paintList();
          paintDetail();
        }
        toast(next === "중지" ? "사용 중지로 바꿨습니다." : "사용으로 바꿨습니다.");
      })
      .catch((error) => toast(error.message || "사용 여부를 바꾸지 못했습니다."));
  }

  function orderNoPrefix(day) {
    return formatDate(day).slice(2).replace(/-/g, "");
  }

  function peekOrderNo() {
    const prefix = orderNoPrefix(new Date());
    let seq = 0;
    data.orders.forEach((order) => {
      const id = String(order.id || "");
      if (id.length === 10 && id.startsWith(prefix) && /^\d{4}$/.test(id.slice(6))) {
        seq = Math.max(seq, Number(id.slice(6)));
      }
    });
    return prefix + String(seq + 1).padStart(4, "0");
  }

  function discardOrderDrafts(exceptTempId) {
    data.orders = data.orders.filter((order) => !order.draft || order.tempId === exceptTempId);
  }

  function isDraftOrderSelected() {
    return state.module === "orders" && !!selectedOrder()?.draft;
  }

  function newOrder() {
    discardOrderDrafts();
    const order = {
      tempId: "ONEW-" + orderSeq++,
      id: peekOrderNo(),
      draft: true,
      date: formatDate(new Date()),
      due: formatDate(new Date()),
      vendor: "",
      buyer: actor(),
      status: "작성",
      currency: "KRW",
      vat: "별도",
      note: "",
      lines: [{ code: "", name: "", spec: "", unit: "EA", qty: 0, price: 0 }]
    };
    data.orders.unshift(order);
    state.filters = {};
    renderCriteria();
    state.selectedId = order.tempId;
    renderWorkspace();
    toast("작성 문서를 열었습니다. 저장 전에는 목록에 나타나지 않습니다.");
    const input = $("composite").querySelector('.detail-pane input[data-field="vendor"]');
    if (input) input.focus();
    fetch(apiBase() + "/orders/next-no", { headers: authHeaders(false) })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok || !body.id) return;
        if (!order.draft) return;
        order.id = body.id;
        paintDetail();
      })
      .catch(() => {});
  }

  function orderPayload(order) {
    return {
      date: order.date,
      due: order.due,
      vendor: order.vendor,
      buyer: order.buyer,
      currency: order.currency || "KRW",
      vat: order.vat || "별도",
      note: order.note || "",
      lines: (order.lines || []).map((line) => ({
        code: line.code || "",
        name: line.name || "",
        spec: line.spec || "",
        unit: line.unit || "",
        qty: Number(line.qty || 0),
        price: Number(String(line.price || 0).replace(/,/g, "")),
        due: order.due || ""
      }))
    };
  }

  function persistOrder(order) {
    const creating = !!order.draft || !order.id;
    const path = creating ? "/orders" : "/orders/" + encodeURIComponent(order.id);
    return fetch(apiBase() + path, {
      method: creating ? "POST" : "PATCH",
      headers: authHeaders(true),
      body: JSON.stringify(orderPayload(order))
    }).then(async (response) => {
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(body.message || "발주를 저장하지 못했습니다.");
      applySaved(order, body);
      return order;
    });
  }

  function saveOrder() {
    const order = selectedOrder();
    if (!order || order.status !== "작성") return;
    if (!ensureOrderContractPrices(order)) return;
    persistOrder(order)
      .then(() => toast("발주를 저장했습니다."))
      .catch((error) => toast(error.message || "발주를 저장하지 못했습니다."));
  }

  function confirmOrder() {
    const order = selectedOrder();
    if (!order || !order.lines.some((line) => Number(line.qty) > 0 && line.code)) {
      toast("품목코드와 수량이 있는 행이 없습니다.");
      return;
    }
    if (!ensureOrderContractPrices(order)) return;
    if (!order.lines.some((line) => Number(line.qty) > 0 && line.code && activeContractPrice(order.vendor, line.code) != null)) {
      toast("계약단가가 있는 품목과 수량을 입력하세요.");
      return;
    }
    const send = (saved) => fetch(apiBase() + "/orders/" + encodeURIComponent(saved.id) + "/confirm", {
      method: "POST",
      headers: authHeaders(true),
      body: JSON.stringify(orderPayload(saved))
    }).then(async (response) => {
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(body.message || "발주를 확정하지 못했습니다.");
      applySaved(saved, body);
      toast("발주를 확정했습니다.");
    });
    const pending = order.draft || !order.id ? persistOrder(order) : Promise.resolve(order);
    pending.then(send).catch((error) => toast(error.message || "발주를 확정하지 못했습니다."));
  }

  function cancelOrder() {
    const order = selectedOrder();
    if (!order || order.draft) return;
    fetch(apiBase() + "/orders/" + encodeURIComponent(order.id) + "/cancel", {
      method: "POST",
      headers: authHeaders(false)
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "발주를 취소하지 못했습니다.");
        applySaved(order, body);
        toast("발주를 취소했습니다.");
      })
      .catch((error) => toast(error.message || "발주를 취소하지 못했습니다."));
  }

  function removeOrderLocally(order) {
    data.orders = data.orders.filter((row) => row !== order);
    state.selectedId = firstId(filtered());
    paintList();
    paintDetail();
    renderCommand();
    paintTab();
    renderStatus();
  }

  function deleteOrder() {
    const order = selectedOrder();
    if (!order || order.status !== "작성") return;
    const label = order.id || "작성 문서";
    confirmNotice(label + " 발주를 삭제할까요? 작성 중인 문서만 삭제되며 되돌릴 수 없습니다.", () => {
      if (order.draft || !order.id) {
        removeOrderLocally(order);
        toast("작성 문서를 삭제했습니다.");
        return;
      }
      fetch(apiBase() + "/orders/" + encodeURIComponent(order.id), {
        method: "DELETE",
        headers: authHeaders(false)
      })
        .then(async (response) => {
          const body = await response.json().catch(() => ({}));
          if (!response.ok) throw new Error(body.message || "발주를 삭제하지 못했습니다.");
          if (body.audit) data.audit.unshift(body.audit);
          removeOrderLocally(order);
          toast("발주를 삭제했습니다.");
        })
        .catch((error) => toast(error.message || "발주를 삭제하지 못했습니다."));
    }, "삭제");
  }

  function requestPrice() {
    const price = selectedPrice();
    const next = Number(String(price.request).replace(/,/g, ""));
    if (!next || next === Number(price.price)) {
      toast("현재단가와 다른 요청단가를 입력하세요.");
      return;
    }
    if (!price._file) {
      toast("변경요청 공문을 첨부하세요.");
      return;
    }
    const body = new FormData();
    body.append("request", String(next));
    body.append("file", price._file, price._file.name);
    const headers = authHeaders(false);
    fetch(apiBase() + "/prices/" + encodeURIComponent(price.id) + "/request", {
      method: "POST",
      headers: headers,
      body: body
    })
      .then(async (response) => {
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(payload.message || "변경 요청을 저장하지 못했습니다.");
        delete price._file;
        applySaved(price, payload);
        toast("변경 요청을 승인 대기로 저장했습니다.");
      })
      .catch((error) => toast(error.message || "변경 요청을 저장하지 못했습니다."));
  }

  function attachmentLink(record) {
    const file = record.attachment;
    if (!file || !file.name) return el("span", {}, "—");
    return el("button", {
      type: "button",
      class: "link-btn",
      onclick: () => downloadPriceAttachment(record, file)
    }, file.name);
  }

  function historyAttachmentNode(price, row) {
    const file = row.attachment;
    if (!file || !file.name) return "—";
    return el("button", {
      type: "button",
      class: "link-btn",
      onclick: () => downloadPriceAttachment(price, file)
    }, file.name);
  }

  function downloadPriceAttachment(price, file) {
    fetch(apiBase() + "/prices/" + encodeURIComponent(price.id) + "/attachments/" + encodeURIComponent(file.id), {
      headers: authHeaders(false)
    })
      .then(async (response) => {
        if (!response.ok) {
          const body = await response.json().catch(() => ({}));
          throw new Error(body.message || "첨부 파일을 받지 못했습니다.");
        }
        return response.blob().then((blob) => ({ blob: blob, name: file.name }));
      })
      .then(({ blob, name }) => {
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = name;
        link.click();
        URL.revokeObjectURL(url);
      })
      .catch((error) => toast(error.message || "첨부 파일을 받지 못했습니다."));
  }

  function decidePrice(type) {
    const price = selectedPrice();
    if (type === "승인" && !price._file) {
      toast("상부 결제 공문을 첨부하세요.");
      return;
    }
    const body = new FormData();
    body.append("type", type);
    if (type === "승인") {
      body.append("file", price._file, price._file.name);
    }
    fetch(apiBase() + "/prices/" + encodeURIComponent(price.id) + "/decide", {
      method: "POST",
      headers: authHeaders(false),
      body: body
    })
      .then(async (response) => {
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(payload.message || "단가를 처리하지 못했습니다.");
        delete price._file;
        applySaved(price, payload);
        const done = type === "검토" ? "검토를 완료했습니다." : type === "승인" ? "단가를 승인했습니다." : "요청을 반려했습니다.";
        toast(done);
      })
      .catch((error) => toast(error.message || "단가를 처리하지 못했습니다."));
  }

  function pushAudit(action, target, before, after, note) {
    data.audit.unshift({
      at: formatDate(new Date()) + " " + formatTime(new Date()),
      user: actor(),
      action: action,
      target: target,
      before: before,
      after: after,
      note: note
    });
  }

  function actor() {
    if (supplier) return supplierCompany().name;
    return state.buyerName || "김구매";
  }

  function supplierOwns(vendorName) {
    return vendorName === supplierCompany().name;
  }

  function supplierItemCodes() {
    const codes = new Set();
    data.orders.forEach((order) => {
      if (!supplierOwns(order.vendor) || order.status === "작성") return;
      order.lines.forEach((line) => {
        if (line.code) codes.add(line.code);
      });
    });
    data.prices.forEach((price) => {
      if (supplierOwns(price.vendor) && price.code && !price.draft) codes.add(price.code);
    });
    return codes;
  }

  function filtered() {
    const filters = state.filters;
    if (state.module === "smd") {
      if (!isSmdQualityView()) return [];
      const board = state.smdBoard;
      if (!board) return [];
      if (Number(board.stage) === 2) {
        return (board.groups || []).map((group) => Object.assign({ id: group.group, code: group.group, name: group.group }, group));
      }
      return filteredSmdProducts(board);
    }
    if (state.module === "orders") {
      if (isMaterialsView()) {
        const board = state.materialBoard;
        if (!board) return [];
        return filteredMaterialProducts(board);
      }
      if (isPsiView()) {
        const board = state.psiBoard;
        if (!board) return [];
        return filteredPsiItems(board);
      }
      return data.orders.filter((order) => {
        if (order.draft) return false;
        if (supplier && (!supplierOwns(order.vendor) || order.status === "작성")) return false;
        if (supplier && state.supplierView === "statement" && order.status !== "확정") return false;
        if (filters.from && order.date < filters.from) return false;
        if (filters.to && order.date > filters.to) return false;
        if (filters.status && filters.status !== "전체" && order.status !== filters.status) return false;
        if (filters.vendor && !order.vendor.includes(filters.vendor)) return false;
        if (filters.q && !orderBlob(order).includes(filters.q.toLowerCase())) return false;
        return true;
      });
    }
    if (state.module === "prices") {
      return data.prices.filter((price) => {
        if (price.draft) return false;
        if (supplier && !supplierOwns(price.vendor)) return false;
        if (filters.status && filters.status !== "전체" && price.status !== filters.status) return false;
        if (filters.vendor && !price.vendor.includes(filters.vendor)) return false;
        if (filters.q && !(price.code + price.name + price.spec).toLowerCase().includes(filters.q.toLowerCase())) return false;
        return true;
      });
    }
    if (state.module === "items") {
      const traded = supplier ? supplierItemCodes() : null;
      return data.items.filter((item) => {
        if (traded && !traded.has(item.code)) return false;
        if (filters.use && filters.use !== "전체" && item.use !== filters.use) return false;
        if (filters.group && filters.group !== "전체" && item.group !== filters.group) return false;
        if (filters.q && !(item.code + item.name + item.spec).toLowerCase().includes(filters.q.toLowerCase())) return false;
        return true;
      });
    }
    if (state.module === "products") {
      return data.products.filter((product) => {
        if (filters.use && filters.use !== "전체" && product.use !== filters.use) return false;
        if (filters.company && filters.company !== "전체" && product.company !== filters.company) return false;
        if (filters.q && !(product.code + product.name + (product.project || "") + (product.company || "")).toLowerCase().includes(filters.q.toLowerCase())) return false;
        return true;
      });
    }
    if (state.module === "vendors") {
      return data.vendors.filter((vendor) => {
        if (supplier && vendor.code !== supplierCompany().code) return false;
        if (filters.use && filters.use !== "전체" && vendor.use !== filters.use) return false;
        if (filters.group && filters.group !== "전체") {
          const chosen = String(vendor.group || "").trim();
          const matches = chosen ? chosen === filters.group : vendorGroups(vendor).includes(filters.group);
          if (!matches) return false;
        }
        if (filters.q && !(vendor.code + vendor.name + vendor.contact + (vendor.title || "") + (vendor.contactPhone || "")).toLowerCase().includes(filters.q.toLowerCase())) return false;
        return true;
      });
    }
    if (isReqModule()) {
      return (data.requisitions || []).filter((row) => {
        if (filters.status && filters.status !== "전체" && row.status !== filters.status) return false;
        if (filters.company && filters.company !== "전체" && row.company !== filters.company) return false;
        const hay = [row.id, row.company, row.department, row.writer, (row.lines || []).map((line) => line.name).join(" ")].join(" ");
        if (filters.q && !hay.toLowerCase().includes(filters.q.toLowerCase())) return false;
        return true;
      });
    }
    if (state.module === "accounts") {
      return data.accounts.filter((account) => {
        if (filters.group && filters.group !== "전체" && (account.group || "구매") !== filters.group) return false;
        if (filters.role && filters.role !== "전체" && account.role !== filters.role) return false;
        if (filters.use && filters.use !== "전체" && account.use !== filters.use) return false;
        if (filters.q && !(account.username + account.name).toLowerCase().includes(filters.q.toLowerCase())) return false;
        return true;
      });
    }
    if (state.module === "closing") {
      return [];
    }
    if (state.module === "sales") {
      if (state.salesView === "orders") {
        return data.salesOrders.filter((row) => {
          // 저장 전 초안·문서번호 없는 행은 등록 목록에 넣지 않음
          if (row.draft || !String(row.doc_no || "").trim()) return false;
          if (filters.company && filters.company !== "전체" && row.company !== filters.company) return false;
          const parts = (row.lines || []).map((line) => line.part_number).join(" ");
          const hay = [row.doc_no, row.ship_to_code, row.ship_to_address, row.original_name, row.company, parts].join(" ");
          if (filters.q && !hay.toLowerCase().includes(filters.q.toLowerCase())) return false;
          return true;
        });
      }
      if (state.salesView === "weeks") {
        return ediWeekBoard().rows.filter((row) => {
          if (filters.company && filters.company !== "전체" && row.company !== filters.company) return false;
          const hay = [row.part_number, row.part_name, row.ship_to_name, row.ship_to_code, row.company].join(" ");
          if (filters.q && !hay.toLowerCase().includes(filters.q.toLowerCase())) return false;
          return true;
        });
      }
      if (state.salesView === "compare") {
        return compareVisibleProducts(ediCompareBoard()).map((product) => Object.assign({ id: product.key }, product));
      }
      if (state.salesView === "revisions") {
        return data.products.filter((row) => {
          const isRevisionDraft = !!(row.draft && row._revision);
          const isRevisionSaved = !row.draft && !!String(row.prev_code || "").trim();
          if (!isRevisionDraft && !isRevisionSaved) return false;
          if (filters.use && filters.use !== "전체" && row.use !== filters.use) return false;
          if (filters.company && filters.company !== "전체" && row.company !== filters.company) return false;
          const lineage = Array.isArray(row.lineage) ? row.lineage.join(" ") : "";
          const hay = [row.code, row.name, row.prev_code, row.project, row.company, lineage].join(" ");
          if (filters.q && !hay.toLowerCase().includes(filters.q.toLowerCase())) return false;
          return true;
        });
      }
      const rows = state.salesView === "projects" ? data.projects : data.locations;
      return rows.filter((row) => {
        if (filters.use && filters.use !== "전체" && row.use !== filters.use) return false;
        if (filters.company && filters.company !== "전체" && row.company !== filters.company) return false;
        const hay = state.salesView === "projects"
          ? row.code + (row.name || "") + (row.company || "")
          : row.code + (row.address || "") + (row.company || "");
        if (filters.q && !hay.toLowerCase().includes(filters.q.toLowerCase())) return false;
        return true;
      });
    }
    const visibleOrders = supplier
      ? data.orders.filter((order) => supplierOwns(order.vendor) && order.status !== "작성").map((order) => order.id)
      : [];
    const tradedCodes = supplier ? supplierItemCodes() : new Set();
    return data.audit.filter((row) => {
      const isPriceAction = ["변경요청", "검토", "승인", "반려"].includes(row.action)
        || (row.action === "등록" && /^\d{1,3}(,\d{3})*$/.test(String(row.after || "")));
      if (!isPriceAction) return false;
      if (supplier && row.user !== supplierCompany().name && !visibleOrders.includes(row.target) && !tradedCodes.has(row.target)) return false;
      if (filters.action && filters.action !== "전체" && row.action !== filters.action) return false;
      if (filters.q && !(row.user + row.target + row.note + row.action).toLowerCase().includes(filters.q.toLowerCase())) return false;
      return true;
    });
  }

  function sortRows(rows) {
    const key = state.sortKey;
    const dir = state.sortDir === "asc" ? 1 : -1;
    return rows.slice().sort((a, b) => {
      const av = sortValue(a, key);
      const bv = sortValue(b, key);
      if (av < bv) return -1 * dir;
      if (av > bv) return 1 * dir;
      return 0;
    });
  }

  function sortValue(row, key) {
    if (key === "amount") return orderAmount(row);
    const value = row[key];
    if (typeof value === "number") return value;
    return value == null ? "" : String(value);
  }

  function syncListRow(record) {
    const tr = $("composite").querySelector('tr[data-id="' + cssEscape(rowId(record)) + '"]');
    if (!tr) return;
    const cells = tr.children;
    if (state.module === "orders") {
      cells[0].textContent = record.id || "";
      cells[1].textContent = record.date;
      if (supplier) {
        cells[2].replaceChildren(stateNode(record.status));
        cells[3].textContent = money(orderAmount(record));
      } else {
        cells[2].textContent = record.vendor;
        cells[3].replaceChildren(stateNode(record.status));
        cells[4].textContent = money(orderAmount(record));
      }
    } else if (state.module === "prices") {
      cells[0].textContent = record.code;
      cells[1].textContent = record.name;
      if (supplier) {
        cells[2].textContent = money(record.price);
        cells[3].textContent = record.from;
        cells[4].replaceChildren(stateNode(record.status));
      } else {
        cells[2].textContent = record.vendor;
        cells[3].textContent = money(record.price);
        cells[4].textContent = record.from;
        cells[5].replaceChildren(stateNode(record.status));
      }
    } else if (state.module === "items") {
      cells[0].textContent = record.code;
      cells[1].textContent = record.name;
      cells[2].textContent = record.spec;
      cells[3].textContent = record.unit;
      cells[4].textContent = record.group;
      cells[5].textContent = record.division || "";
      cells[6].textContent = record.department || "";
      cells[7].replaceChildren(stateNode(record.use));
    } else if (state.module === "products") {
      cells[0].textContent = record.code;
      cells[1].textContent = record.name;
      cells[2].textContent = record.project || "";
      cells[3].textContent = record.company || "";
      cells[4].textContent = record.unit || "EA";
      cells[5].textContent = String(productBomLines(record).filter((line) => line.code).length || record.bomLines || 0);
      cells[6].replaceChildren(stateNode(record.use));
    } else if (state.module === "sales") {
      if (state.salesView === "orders") {
        cells[0].textContent = record.doc_no || (record.draft ? "신규" : "");
        cells[1].textContent = record.ship_to_code || "";
        cells[2].textContent = record.ship_to_address || "";
        cells[3].textContent = String(record.part_count || 0);
        cells[4].textContent = String(record.line_count || (record.lines || []).length || 0);
        cells[5].textContent = record.release_date || "";
        cells[6].textContent = record.company || "";
      } else if (state.salesView === "projects") {
        cells[0].textContent = record.code || "";
        cells[1].textContent = record.name || "";
        cells[2].textContent = record.company || "";
        cells[3].replaceChildren(stateNode(record.use));
      } else if (state.salesView === "revisions") {
        cells[0].textContent = record.code || "";
        cells[1].textContent = record.name || "";
        cells[2].textContent = record.prev_code || "";
        cells[3].textContent = Array.isArray(record.lineage) ? record.lineage.join(" → ") : "";
        cells[4].textContent = record.project || "";
        cells[5].textContent = record.company || "";
        cells[6].replaceChildren(stateNode(record.use));
      } else {
        cells[0].textContent = record.code || "";
        cells[1].textContent = record.address || "";
        cells[2].textContent = record.company || "";
        cells[3].textContent = record.loc_type || "Ship To";
        cells[4].replaceChildren(stateNode(record.use));
      }
    } else if (state.module === "vendors") {
      cells[0].textContent = record.code;
      cells[1].textContent = record.name;
      cells[2].textContent = record.bizNo;
      cells[3].textContent = record.contact;
      cells[4].textContent = record.title || "";
      cells[5].textContent = record.contactPhone || "";
      cells[6].replaceChildren(stateNode(record.use));
      cells[7].replaceChildren(stateNode(record.auth || "미인증"));
      cells[8].textContent = vendorClassText(record);
    } else if (state.module === "accounts") {
      cells[0].textContent = record.username;
      cells[1].textContent = record.name;
      cells[2].replaceChildren(stateNode(record.role));
      cells[3].replaceChildren(stateNode(record.use));
    }
  }

  function updateOrderFoot(lines, record) {
    const qtyCell = lines.querySelector('[data-foot="qty"]');
    const amountCell = lines.querySelector('[data-foot="amount"]');
    if (qtyCell) qtyCell.textContent = qty(record.lines.reduce((sum, line) => sum + Number(line.qty || 0), 0));
    if (amountCell) amountCell.textContent = money(orderAmount(record));
  }

  function paintTab() {
    const tab = $("doc-tab");
    const record = selectedRecord();
    let text = supplier && state.module === "orders" ? supplierViewLabel() : TITLES[state.module];
    if (record && state.module === "orders") text = (record.id || "신규") + " 발주";
    else if (record && state.module === "prices") text = record.code + " 단가";
    else if (record && state.module === "items") text = (record.code || "신규") + " 품목";
    else if (record && state.module === "products") {
      text = (record.code || "신규") + (state.productView === "bom" ? " BOM" : " 제품");
    } else if (record && state.module === "vendors") text = (record.code || "신규") + " 협력사";
    else if (record && state.module === "accounts") text = (record.username || "신규") + " 계정";
    else if (record && isReqModule()) text = (record.id || "신규") + " " + TITLES[state.module];
    else if (state.module === "audit") text = "변경 이력";
    else if (state.module === "closing") text = (state.closingMonth || "마감") + " 마감";
    else if (record && state.module === "sales") {
      if (state.salesView === "weeks") text = (record.part_number || "") + " 주차별";
      else if (state.salesView === "compare") text = (record.part_number || "") + " 비교";
      else if (state.salesView === "orders") text = (record.doc_no || "신규") + " EDI";
      else if (state.salesView === "revisions") text = (record.code || "신규") + " 설변";
      else text = (record.code || "신규") + (state.salesView === "projects" ? " 프로젝트" : " 입고처");
    }
    else if (state.module === "sales") {
      text = state.salesView === "orders" ? "EDI"
        : state.salesView === "weeks" ? "주차별"
        : state.salesView === "compare" ? "비교"
        : state.salesView === "projects" ? "프로젝트"
          : state.salesView === "revisions" ? "설변관리" : "입고처";
    }
    if (isPoFormView()) text = poRangeTitle() + poNumberSuffix();
    else if (isPoVendorView()) text = "발주업체";
    else if (isPoItemsView()) text = "발주품목";
    tab.replaceChildren(el("span", {}, text));
  }

  function renderStatus() {
    const rows = filtered();
    const record = selectedRecord();
    const pending = pendingPriceRequests();
    let left = isPoFormView()
      ? poRangeTitle() + poNumberSuffix() + " · " + poGridRows().length + "행"
      : isPoVendorView()
        ? poVendorRows().length + "곳"
        : isPoItemsView()
        ? poItemRows().length + "건"
        : rows.length + "건";
    if (record && state.module === "orders") left += "  ·  " + (record.id || "신규") + "  ·  공급가액 " + money(orderAmount(record));
    else if (record && state.module === "prices") left += "  ·  " + record.code + "  ·  " + money(record.price);
    else if (record && state.module === "items") left += "  ·  " + (record.code || "신규");
    else if (record && state.module === "products") left += "  ·  " + (record.code || "신규") + "  ·  " + (record.company || "");
    else if (record && state.module === "sales") {
      if (state.salesView === "weeks") left += "  ·  " + (record.part_number || "") + "  ·  주차 " + ediWeekBoard().weeks.length;
      else if (state.salesView === "compare") left += "  ·  " + (record.part_number || "") + "  ·  " + (record.ship_to_name || "");
      else if (state.salesView === "orders") left += "  ·  " + (record.doc_no || "신규") + "  ·  " + (record.ship_to_code || record.original_name || "");
      else if (state.salesView === "revisions") left += "  ·  " + (record.code || "신규") + "  ·  " + (record.prev_code || "");
      else left += "  ·  " + (record.code || "신규") + "  ·  " + ((state.salesView === "projects" ? record.name : record.address) || "");
    }
    else if (record && state.module === "vendors") left += "  ·  " + (record.code || "신규") + "  ·  " + (record.name || "");
    else if (record && state.module === "accounts") {
      left += "  ·  " + (record.username || "신규") + "  ·  " + (record.group || "구매") + "  ·  " + (record.role || "");
    }
    const message = pending > 0
      ? pendingPriceLabel() + " " + pending + "건 · 단가에서 " + (isBuyerApprover() ? "승인·반려" : "검토") + "하세요"
      : state.message;
    $("statusbar").replaceChildren(
      el("span", {}, left),
      el("span", { class: "msg" + (pending > 0 ? " is-alert" : "") }, message),
      el("span", { class: "hint" }, state.api + "  ·  ↑↓ 행 이동")
    );
    renderPendingSignals();
  }

  function poPdfAsset(file) {
    const script = document.querySelector("script[src*='app.js']");
    const src = script && script.src ? script.src : location.origin + "/js/app.js";
    return new URL("vendor/" + file, src).href;
  }

  function loadPoPdfLibs() {
    function load(src, ready) {
      if (ready()) return Promise.resolve();
      return new Promise((resolve, reject) => {
        const script = document.createElement("script");
        script.src = src;
        script.onload = () => (ready() ? resolve() : reject(new Error("PDF 라이브러리를 불러오지 못했습니다.")));
        script.onerror = () => reject(new Error("PDF 라이브러리를 불러오지 못했습니다."));
        document.head.appendChild(script);
      });
    }
    return load(poPdfAsset("html2canvas.min.js"), () => typeof window.html2canvas === "function")
      .then(() => load(poPdfAsset("jspdf.umd.min.js"), () => window.jspdf && window.jspdf.jsPDF));
  }

  function poPdfGroups(days) {
    const groups = [];
    const byVendor = {};
    filteredPoRows().forEach((line) => {
      const vendor = line.vendor || "";
      if (!byVendor[vendor]) {
        byVendor[vendor] = { vendor: vendor, items: [], number: "" };
        groups.push(byVendor[vendor]);
      }
      byVendor[vendor].number = poVendorNumber(vendor);
      byVendor[vendor].items.push({
        code: line.code || "",
        name: poItemName(line.code) || line.name || "",
        values: days.map((iso) => {
          const qty = Number(poCellQty(line.code, "발주", iso) || 0);
          return Number.isFinite(qty) ? qty : 0;
        })
      });
    });
    return groups;
  }

  function poPdfKoreanDate(dateObj) {
    return dateObj.getFullYear() + "년 " + (dateObj.getMonth() + 1) + "월 " + dateObj.getDate() + "일";
  }

  function poVendorContactLine(name) {
    const vendor = (data.vendors || []).find((row) => !row.draft && String(row.name || "").trim() === String(name || "").trim());
    if (!vendor) return "";
    const person = [String(vendor.contact || "").trim(), String(vendor.title || "").trim()].filter(Boolean).join(" ");
    const phone = String(vendor.contactPhone || "").trim();
    if (person && phone) return person + " : " + phone;
    return person || phone;
  }

  function buildPoPdfPage(group, days) {
    const start = parseBoardDay(state.poFrom) || today;
    const page = el("section", { class: "po-pdf-page" });
    const top = el("table", { class: "po-pdf-top" });
    const month = el("td", { class: "month" });
    month.append(el("div", { class: "num" }, String(start.getMonth() + 1)), el("div", { class: "unit" }, "월"));
    const title = el("td", { class: "title-wrap" });
    title.append(el("div", { class: "doc-title" }, "구매발주서"), el("div", { class: "doc-vendor" }, group.vendor || ""));
    const signParts = [el("div", { class: "lab" }, el("div", { class: "ch1" }, "결"), el("div", { class: "ch2" }, "재"))];
    ["작성", "검토", "승인"].forEach((label, index) => {
      signParts.push(
        el("div", { class: "stack s" + (index + 1) }, el("div", { class: "role" }, label), el("div", { class: "blank" }))
      );
    });
    const sign = el("div", { class: "po-pdf-sign" }, signParts);
    top.append(el("tr", {}, [month, title, el("td", { class: "sign-cell" }, sign)]));
    const meta = el("table", { class: "po-pdf-meta" });
    meta.append(
      el("tr", {}, [el("th", {}, "수신"), el("td", {}, group.vendor || ""), el("td", {}, poVendorContactLine(group.vendor))]),
      el("tr", {}, [el("th", {}, "발신"), el("td", {}, "지에스테크"), el("td", {}, "배종완 차장 : 010-8908-7909")])
    );
    const grid = el("table", { class: "po-pdf-grid" });
    const head = el("tr");
    head.append(el("th", { class: "seq" }, "순번"), el("th", { class: "code" }, "품번"), el("th", { class: "name" }, "품명"));
    days.forEach((iso) => {
      head.append(el("th", { class: "day" + (isKoreaRedDay(iso) ? " off" : "") }, poDayLabel(iso, days)));
    });
    head.append(el("th", { class: "sum" }, "발주 누계"), el("th", { class: "note" }, "비고"));
    grid.append(el("thead", {}, head));
    const body = el("tbody");
    group.items.forEach((item, itemIndex) => {
      const tr = el("tr");
      tr.append(el("td", { class: "seq" }, String(itemIndex + 1)));
      tr.append(el("td", { class: "code" }, item.code));
      tr.append(el("td", { class: "name" }, item.name));
      item.values.forEach((qty, dayIndex) => {
        const off = isKoreaRedDay(days[dayIndex]);
        tr.append(el("td", { class: "qty" + (off ? " off" : "") }, qty ? poQtyText(qty) : ""));
      });
      const total = item.values.reduce((sum, qty) => sum + qty, 0);
      tr.append(el("td", { class: "sum" + (total ? " hot" : "") }, total ? poQtyText(total) : ""));
      tr.append(el("td", { class: "note" }, ""));
      body.append(tr);
    });
    grid.append(body);
    const notes = el("div", {}, [
      el("div", {}, "*참조"),
      el("div", {}, "1. 상기 발주는 당사 생산계획 및 OEM사에 따라 변경될 수 있습니다."),
      el("div", {}, "2. 월 (예상)발주와 (확정)발주 수량의 차이가 있을 수 있으니 주기적인 재고확인 바랍니다."),
      el("div", {}, "3. 당사 사정에 따라 발주변경을 대비하여, 최소 3일분 이상의 안전재고를 확보 바랍니다."),
      el("div", {}, "4. 상기 발주서 검토 후 조정 필요 시, 1일 이내 회신바랍니다.")
    ]);
    const confirm = el("div", {}, [
      el("div", {}, "*상기 발주서 내용으로 입고함에 문제가 없음을 확인함."),
      el("div", {}, "확인자 : (서명)"),
      el("div", { style: "margin-top:8px" }, "상기 내용 확인 및 서명 후 당사로 재 회신 바랍니다."),
      el("div", {}, "<지엠에스이모빌리티(주)> Fax: 055)055-586-5114")
    ]);
    const foot = el("table", { class: "po-pdf-foot" });
    foot.append(el("tr", {}, [el("td", { class: "notes" }, notes), el("td", { class: "confirm" }, confirm)]));
    const issued = el("table", { class: "po-pdf-date" });
    issued.append(
      el("tr", {}, [
        el("td", {}, "발주번호: " + (group.number || poVendorNumber(group.vendor))),
        el("td", { class: "issued" }, "발주일자: " + poPdfKoreanDate(today))
      ])
    );
    page.append(top, meta, issued, grid, foot);
    return page;
  }

  function snapPoPdfSign(page) {
    const sign = page.querySelector(".po-pdf-sign");
    if (!sign) return;
    const left = sign.getBoundingClientRect().left - page.getBoundingClientRect().left;
    const delta = left - Math.round(left);
    if (Math.abs(delta) < 0.01) return;
    const current = parseFloat(window.getComputedStyle(sign).marginLeft) || 0;
    sign.style.marginLeft = (current - delta) + "px";
  }

  function grayscaleCanvas(canvas) {
    const ctx = canvas.getContext("2d");
    const image = ctx.getImageData(0, 0, canvas.width, canvas.height);
    const data = image.data;
    for (let index = 0; index < data.length; index += 4) {
      const gray = Math.round(data[index] * 0.299 + data[index + 1] * 0.587 + data[index + 2] * 0.114);
      data[index] = gray;
      data[index + 1] = gray;
      data[index + 2] = gray;
    }
    ctx.putImageData(image, 0, 0);
  }

  function addCanvasToPdf(pdf, canvas) {
    const margin = 6;
    const pageW = pdf.internal.pageSize.getWidth();
    const pageH = pdf.internal.pageSize.getHeight();
    const imgW = pageW - margin * 2;
    const pxPerMm = canvas.width / imgW;
    const pagePx = Math.max(1, Math.floor((pageH - margin * 2) * pxPerMm));
    let offset = 0;
    let first = true;
    while (offset < canvas.height) {
      const sliceH = Math.min(pagePx, canvas.height - offset);
      const slice = document.createElement("canvas");
      slice.width = canvas.width;
      slice.height = sliceH;
      slice.getContext("2d").drawImage(canvas, 0, offset, canvas.width, sliceH, 0, 0, canvas.width, sliceH);
      if (!first) pdf.addPage();
      first = false;
      pdf.addImage(slice.toDataURL("image/jpeg", 0.92), "JPEG", margin, margin, imgW, sliceH / pxPerMm);
      offset += sliceH;
    }
  }

  function showPoPdfUrl(url) {
    const old = document.querySelector(".po-pdf-preview");
    if (old) {
      if (old.dataset.url) URL.revokeObjectURL(old.dataset.url);
      old.remove();
    }
    const close = el("button", { type: "button", class: "po-pdf-close" }, "닫기");
    const frame = el("iframe", { class: "po-pdf-frame", src: url, title: "구매발주서" });
    const wrap = el("div", { class: "po-pdf-preview" }, close, frame);
    wrap.dataset.url = url;
    close.addEventListener("click", () => {
      URL.revokeObjectURL(url);
      wrap.remove();
    });
    document.body.appendChild(wrap);
  }

  function showPoPdfPreview(pdf) {
    showPoPdfUrl(pdf.output("bloburl"));
  }

  function openOrderPdf(order) {
    if (!order || !order.id) return;
    fetch(apiBase() + "/orders/" + encodeURIComponent(order.id) + "/pdf", { headers: authHeaders(false) })
      .then(async (response) => {
        if (response.status === 401 || response.status === 403) {
          forceLogout();
          throw new Error("다시 로그인하세요.");
        }
        if (!response.ok) {
          const body = await response.json().catch(() => ({}));
          throw new Error(body.message || "발주서 PDF를 불러오지 못했습니다.");
        }
        return response.blob();
      })
      .then((blob) => showPoPdfUrl(URL.createObjectURL(blob)))
      .catch((err) => toast((err && err.message) || "발주서 PDF를 불러오지 못했습니다."));
  }

  function savePoFormPdf() {
    if (state.poPdfBusy) return;
    ensurePoRange();
    const days = poRangeDays();
    const groups = poPdfGroups(days);
    if (!days.length || !groups.length) {
      toast("PDF로 저장할 발주 내용이 없습니다.");
      return;
    }
    state.poPdfBusy = true;
    toast("PDF를 만들고 있습니다.");
    const host = el("div", { class: "po-pdf-host" });
    document.body.appendChild(host);
    loadPoNumbers()
      .then(() => {
        groups.forEach((group) => {
          group.number = poVendorNumber(group.vendor);
        });
        if (groups.some((group) => !group.number)) throw new Error("발주서 탭에서 저장하면 발주번호가 만들어집니다.");
        return loadPoPdfLibs();
      })
      .then(async () => {
        const pdf = new window.jspdf.jsPDF({ orientation: "l", unit: "mm", format: "a3" });
        for (let index = 0; index < groups.length; index += 1) {
          host.replaceChildren(buildPoPdfPage(groups[index], days));
          snapPoPdfSign(host.firstChild);
          const canvas = await window.html2canvas(host.firstChild, { scale: 2, backgroundColor: "#ffffff" });
          grayscaleCanvas(canvas);
          if (index > 0) pdf.addPage();
          addCanvasToPdf(pdf, canvas);
        }
        const filename = "구매발주서_" + state.poFrom + "_" + state.poTo + ".pdf";
        pdf.save(filename);
        showPoPdfPreview(pdf);
        toast("구매발주서 PDF를 저장했습니다.");
      })
      .catch((err) => toast((err && err.message) || "PDF를 만들지 못했습니다."))
      .then(() => {
        state.poPdfBusy = false;
        if (host.parentNode) host.parentNode.removeChild(host);
      });
  }

  function printCurrent() {
    const root = $("print-root");
    root.className = "print-root";
    root.replaceChildren();
    if (isPoFormView()) {
      savePoFormPdf();
      return;
    }
    if (isPoItemsView()) {
      const rows = poItemRows();
      root.append(el("h1", {}, "발주품목"));
      root.append(el("div", { class: "print-meta" }, el("span", {}, (state.poItemVendor || "업체") + " · 품목 " + rows.length)));
      root.append(buildPoLineTable(rows, false));
      window.print();
      return;
    }
    if (state.module === "orders" && selectedOrder()) printOrder(root, selectedOrder());
    else if (state.module === "sales" && state.salesView === "compare") {
      root.append(el("h1", {}, "해외 수출품 발주량 변화"));
      const board = ediCompareBoard();
      const products = compareVisibleProducts(board);
      root.append(
        el(
          "div",
          { class: "print-meta" },
          el("span", {}, "제품 " + products.length + " · 주차 " + board.weeks.length),
          el("span", {}, state.compareOnlyDiff ? "변경만" : "전체")
        )
      );
      root.append(buildCompareExcelTable(board, products));
    } else if (state.module === "sales" && state.salesView === "weeks") {
      root.append(el("h1", {}, "해외 수출품 출하 스케줄"));
      const board = ediWeekBoard();
      const products = filtered();
      root.append(
        el(
          "div",
          { class: "print-meta" },
          el("span", {}, "품번 " + products.length + " · 주차 " + board.weeks.length)
        )
      );
      root.append(buildWeekExcelTable(board, products));
    } else {
      printTable(root, TITLES[state.module], listColumns(), sortRows(filtered()));
    }
    window.print();
  }

  function printStatementCurrent() {
    const order = selectedOrder();
    if (!order || order.status !== "확정") {
      toast("확정된 발주만 거래명세표를 출력할 수 있습니다.");
      return;
    }
    const root = $("print-root");
    root.className = "print-root statement";
    root.replaceChildren();
    printStatement(root, order);
    window.print();
  }

  function printOrder(root, order) {
    root.append(el("h1", {}, "발주서"));
    root.append(el("div", { class: "print-meta" }, el("span", {}, "구매사 " + buyerCompanyName()), el("span", {}, order.id)));
    const head = el("table");
    head.append(printRow(["문서번호", order.id, "상태", order.status, "발주일", order.date, "납기일", order.due]));
    head.append(printRow(["협력사", order.vendor, "담당", order.buyer, "통화", order.currency || "KRW", "부가세", order.vat || "별도"]));
    head.append(printRow(["비고", order.note || " ", "", "", "", "", "", ""]));
    root.append(head, printOrderLines(order));
    const sign = el("div", { class: "print-sign" }, el("div", {}, "담당"), el("div", {}, "승인"));
    root.append(sign, el("p", { class: "print-note" }, "부가세 별도. " + buyerCompanyName() + " 지정 발주 양식입니다."));
  }

  const CODE39_MAP = {
    "0": "nnnwwnwnn", "1": "wnnwnnnnw", "2": "nnwwnnnnw", "3": "wnwwnnnnn",
    "4": "nnnwwnnnw", "5": "wnnwwnnnn", "6": "nnwwwnnnn", "7": "nnnwnnwnw",
    "8": "wnnwnnwnn", "9": "nnwwnnwnn", "A": "wnnnnwnnw", "B": "nnwnnwnnw",
    "C": "wnwnnwnnn", "D": "nnnnwwnnw", "E": "wnnnwwnnn", "F": "nnwnwwnnn",
    "G": "nnnnnwwnw", "H": "wnnnnwwnn", "I": "nnwnnwwnn", "J": "nnnnwwwnn",
    "K": "wnnnnnnww", "L": "nnwnnnnww", "M": "wnwnnnnwn", "N": "nnnnwnnww",
    "O": "wnnnwnnwn", "P": "nnwnwnnwn", "Q": "nnnnnnwww", "R": "wnnnnnwwn",
    "S": "nnwnnnwwn", "T": "nnnnwnwwn", "U": "wwnnnnnnw", "V": "nwwnnnnnw",
    "W": "wwwnnnnnn", "X": "nwnnwnnnw", "Y": "wwnnwnnnn", "Z": "nwwnwnnnn",
    "-": "nwnnnnwnw", ".": "wwnnnnwnn", " ": "nwwnnnwnn", "*": "nwnnwnwnn"
  };

  function buildBarcodeSvg(value) {
    const clean = String(value || "").toUpperCase().replace(/[^0-9A-Z\-. ]/g, "");
    if (!clean) return null;
    const encoded = "*" + clean + "*";
    const ns = "http://www.w3.org/2000/svg";
    let x = 6;
    const rects = [];
    for (let i = 0; i < encoded.length; i += 1) {
      const pattern = CODE39_MAP[encoded[i]];
      if (!pattern) continue;
      for (let j = 0; j < pattern.length; j += 1) {
        const w = pattern[j] === "w" ? 3 : 1;
        if (j % 2 === 0) rects.push({ x, w });
        x += w;
      }
      x += 1;
    }
    const width = x + 6;
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 " + width + " 36");
    svg.setAttribute("preserveAspectRatio", "none");
    svg.setAttribute("class", "stmt-barcode-svg");
    rects.forEach((bar) => {
      const rect = document.createElementNS(ns, "rect");
      rect.setAttribute("x", String(bar.x));
      rect.setAttribute("y", "0");
      rect.setAttribute("width", String(bar.w));
      rect.setAttribute("height", "36");
      rect.setAttribute("fill", "#111");
      svg.appendChild(rect);
    });
    return svg;
  }

  function statementDateText(date) {
    const d = date instanceof Date ? date : new Date();
    return d.getFullYear() + "년 " + String(d.getMonth() + 1).padStart(2, "0") + "월 " + String(d.getDate()).padStart(2, "0") + "일";
  }

  function printStatement(root, order) {
    const vendor =
      data.vendors.find((row) => row.name === order.vendor && !row.draft) ||
      (supplier ? supplierCompany() : null) ||
      {};
    const sheet = el("div", { class: "stmt-sheet" });
    sheet.append(el("div", { class: "stmt-title" }, "거 래 명 세 서"));

    const docNo = order.id ? "TS-" + order.id : "";
    const meta = el("table", { class: "stmt-meta" });
    meta.append(
      el("tr", {}, [el("th", {}, "거래일자"), el("td", { class: "center" }, statementDateText(new Date()))]),
      el("tr", {}, [el("th", {}, "문서번호"), el("td", {}, docNo)]),
      el("tr", {}, [
        el("th", {}, ["발주번호", el("br"), "(PO No.)"]),
        el("td", {}, order.id || "")
      ])
    );

    const barcodeInner = el("div", { class: "stmt-barcode-inner" });
    const svg = buildBarcodeSvg(order.id || docNo);
    if (svg) {
      barcodeInner.append(svg, el("div", { class: "stmt-barcode-text" }, order.id || docNo));
    } else {
      barcodeInner.append(el("span", { class: "stmt-barcode-placeholder" }, "바코드"));
    }
    const barcodeBox = el("div", { class: "stmt-barcode" }, [
      el("div", { class: "stmt-barcode-label" }, "바코드"),
      barcodeInner
    ]);
    sheet.append(el("div", { class: "stmt-top" }, [meta, barcodeBox]));

    function partyColgroup() {
      const cg = el("colgroup");
      ["26%", "28%", "16%", "30%"].forEach((w) => cg.append(el("col", { style: "width:" + w })));
      return cg;
    }

    const buyerTable = el("table", { class: "stmt-party" });
    buyerTable.append(
      partyColgroup(),
      el("tr", {}, [el("th", { colspan: "4", class: "stmt-party-head" }, "공급받는 자 (수요처)")]),
      el("tr", {}, [el("th", { class: "lab" }, "회사명"), el("td", { colspan: "3" }, buyerCompanyName())]),
      el("tr", {}, [el("th", { class: "lab" }, "사업자등록번호"), el("td", { colspan: "3" }, "")]),
      el("tr", {}, [el("th", { class: "lab" }, "주 소"), el("td", { colspan: "3" }, "")]),
      el("tr", {}, [
        el("th", { class: "lab" }, "담당자"),
        el("td", {}, order.buyer || ""),
        el("th", { class: "lab-sm" }, "연락처"),
        el("td", {}, "")
      ])
    );

    const vendorContact = [vendor.contact || "", vendor.title || ""].filter(Boolean).join(" ");
    const supplierTable = el("table", { class: "stmt-party" });
    supplierTable.append(
      partyColgroup(),
      el("tr", {}, [el("th", { colspan: "4", class: "stmt-party-head" }, "공급자 (납품처)")]),
      el("tr", {}, [el("th", { class: "lab" }, "회사명"), el("td", { colspan: "3" }, order.vendor || vendor.name || "")]),
      el("tr", {}, [el("th", { class: "lab" }, "사업자등록번호"), el("td", { colspan: "3" }, vendor.bizNo || "")]),
      el("tr", {}, [el("th", { class: "lab" }, "주 소"), el("td", { colspan: "3" }, vendor.address || "")]),
      el("tr", {}, [
        el("th", { class: "lab" }, "담당자"),
        el("td", {}, vendorContact),
        el("th", { class: "lab-sm" }, "연락처"),
        el("td", {}, vendor.contactPhone || vendor.phone || "")
      ])
    );
    sheet.append(el("div", { class: "stmt-parties" }, [buyerTable, supplierTable]));

    const items = el("table", { class: "stmt-items" });
    items.append(
      el("tr", {}, [
        el("th", { class: "col-no" }, "No."),
        el("th", { class: "col-code" }, "품번"),
        el("th", { class: "col-name" }, "품명"),
        el("th", { class: "col-spec" }, "규격"),
        el("th", { class: "col-unit" }, "단위"),
        el("th", { class: "col-qty" }, "납품수량"),
        el("th", { class: "col-note" }, "비고")
      ])
    );
    const lines = order.lines || [];
    const rowCount = Math.max(15, lines.length);
    for (let i = 0; i < rowCount; i += 1) {
      const line = lines[i];
      items.append(
        el("tr", {}, [
          el("td", { class: "center" }, String(i + 1)),
          el("td", {}, line ? line.code || "" : ""),
          el("td", {}, line ? line.name || "" : ""),
          el("td", {}, line ? line.spec || "" : ""),
          el("td", { class: "center" }, line ? line.unit || "" : ""),
          el("td", { class: "num" }, line ? qty(line.qty) : ""),
          el("td", {}, line ? line.note || "" : "")
        ])
      );
    }
    sheet.append(items);

    const remark = el("div", { class: "stmt-remark" }, [
      el("div", { class: "stmt-remark-tab" }, "비 고"),
      el("div", { class: "stmt-remark-body" }, order.note || "")
    ]);
    const sign = el("table", { class: "stmt-sign" });
    sign.append(
      el("tr", {}, [el("th", {}, "납품자"), el("th", {}, "인수자")]),
      el("tr", {}, [
        el("td", {}, el("span", { class: "stmt-sign-mark" }, "(서명)")),
        el("td", {}, el("span", { class: "stmt-sign-mark" }, "(서명)"))
      ])
    );
    sheet.append(el("div", { class: "stmt-bottom" }, [remark, sign]));
    root.append(sheet);
  }

  function printOrderLines(order) {
    const lines = el("table");
    lines.append(
      el(
        "tr",
        {},
        ["No", "품목코드", "품목명", "규격", "단위", "수량", "단가", "공급가액"].map((label, index) => {
          return el("th", { class: index >= 5 ? "num" : "" }, label);
        })
      )
    );
    (order.lines || []).forEach((line, index) => {
      lines.append(
        el("tr", {}, [
          el("td", { class: "num" }, String(index + 1)),
          el("td", {}, line.code),
          el("td", {}, line.name),
          el("td", {}, line.spec),
          el("td", {}, line.unit),
          el("td", { class: "num" }, qty(line.qty)),
          el("td", { class: "num" }, money(line.price)),
          el("td", { class: "num" }, money(lineAmount(line)))
        ])
      );
    });
    lines.append(
      el("tr", {}, [
        el("td", { colspan: "5" }, "합계"),
        el("td", { class: "num" }, qty((order.lines || []).reduce((sum, line) => sum + Number(line.qty || 0), 0))),
        el("td", {}, ""),
        el("td", { class: "num" }, money(orderAmount(order)))
      ])
    );
    return lines;
  }

  function printTable(root, title, columns, rows) {
    root.append(el("h1", {}, title));
    root.append(
      el(
        "div",
        { class: "print-meta" },
        el("span", {}, supplier ? "협력사 " + supplierCompany().name : "구매사 " + buyerCompanyName()),
        el("span", {}, rows.length + "건")
      )
    );
    const table = el("table");
    table.append(el("tr", {}, columns.map((column) => el("th", { class: column.align === "num" ? "num" : "" }, column.label))));
    rows.forEach((row, index) => {
      table.append(el("tr", {}, columns.map((column) => {
        const value = column.render ? column.render(row, index) : row[column.key];
        const text = value && value.nodeType ? value.textContent : (value == null ? "" : String(value));
        return el("td", { class: column.align === "num" ? "num" : "" }, text);
      })));
    });
    root.append(table);
  }

  function printRow(values) {
    return el("tr", {}, values.map((value) => el("td", {}, value)));
  }

  function wireSplitter(splitter, list) {
    splitter.addEventListener("pointerdown", (event) => {
      event.preventDefault();
      splitter.classList.add("is-drag");
      const parent = splitter.parentElement;
      const move = (ev) => {
        const rect = parent.getBoundingClientRect();
        const percent = ((ev.clientX - rect.left) / rect.width) * 100;
        state.split = Math.max(36, Math.min(72, percent));
        list.style.flexBasis = state.split + "%";
      };
      const stop = () => {
        splitter.classList.remove("is-drag");
        window.removeEventListener("pointermove", move);
        window.removeEventListener("pointerup", stop);
      };
      window.addEventListener("pointermove", move);
      window.addEventListener("pointerup", stop);
    });
  }

  function pane(className, title, capId) {
    const node = el("section", { class: "pane " + className });
    const cap = el("div", { class: "pane-cap", id: capId }, el("span", { class: "cap-title" }, el("i"), title), el("span", { class: "cap-meta" }, ""));
    node.append(cap);
    if (className === "detail-pane") {
      node.append(el("div", { class: "form" }));
      node.append(el("div", { class: "pane-cap detail-lines", id: capId + "-lines" }, el("span", { class: "cap-title" }, el("i"), lineCaption()), el("span", { class: "cap-meta" }, "")));
      node.append(el("div", { class: "grid-scroll line-scroll", tabindex: "0" }));
    } else {
      node.append(el("div", { class: "grid-scroll", tabindex: "0", "aria-labelledby": capId }));
    }
    return node;
  }

  function field(label, ...controls) {
    return el("label", { class: "field" }, el("span", {}, label), ...controls);
  }
  function dateInput(key, value) {
    return el("input", { type: "date", "data-filter": key, value: value });
  }
  function textInput(key, className, value) {
    return el("input", { type: "text", class: className, "data-filter": key, value: value });
  }
  function searchInput(key, placeholder) {
    return el("input", { type: "search", "data-filter": key, placeholder: placeholder, value: "" });
  }
  function select(key, options, value) {
    const node = el("select", { "data-filter": key });
    options.forEach((option) => node.append(el("option", { value: option, selected: option === value ? "selected" : null }, option)));
    return node;
  }
  function lineCell(row, index, key, edit, numeric) {
    if (!edit) return numeric ? (key === "qty" ? qty(row[key]) : money(row[key])) : show(row[key]);
    return el("input", {
      class: "cell-input",
      "data-index": String(index),
      "data-key": key,
      value: row[key] == null ? "" : String(row[key])
    });
  }

  function placeLookupList(input, list) {
    const rect = input.getBoundingClientRect();
    list.style.position = "fixed";
    list.style.left = Math.max(8, rect.left) + "px";
    list.style.top = rect.bottom + "px";
    list.style.width = Math.max(rect.width, 280) + "px";
    list.style.right = "auto";
  }

  function lineItemLookup(order, line, index) {
    const root = el("div", { class: "lookup line-lookup" });
    const input = el("input", {
      type: "search",
      class: "cell-input",
      "data-index": String(index),
      "data-key": "code",
      value: line.code || "",
      placeholder: "코드·품목명 검색",
      autocomplete: "off"
    });
    const list = el("div", { class: "lookup-list", hidden: true });
    let active = -1;
    let matches = [];

    function closeList() {
      list.hidden = true;
      list.replaceChildren();
      active = -1;
      matches = [];
    }

    function paintOptions() {
      list.replaceChildren();
      if (!matches.length) {
        list.append(el("div", { class: "lookup-empty" }, "일치하는 품목이 없습니다."));
        placeLookupList(input, list);
        list.hidden = false;
        return;
      }
      matches.forEach((item, optionIndex) => {
        const contract = activeContractPrice(order.vendor, item.code);
        const label =
          item.code +
          "  " +
          item.name +
          (item.spec ? "  / " + item.spec : "") +
          (item.unit ? "  [" + item.unit + "]" : "") +
          (contract != null ? "  " + money(contract) : "");
        const option = el(
          "button",
          {
            type: "button",
            class: "lookup-option" + (optionIndex === active ? " is-active" : ""),
            "data-index": String(optionIndex)
          },
          label
        );
        option.addEventListener("mousedown", (event) => {
          event.preventDefault();
          pickItem(item);
        });
        list.append(option);
      });
      placeLookupList(input, list);
      list.hidden = false;
    }

    function queryItems(text) {
      if (!order.vendor) return [];
      const needle = String(text || "").trim().toLowerCase();
      return data.items
        .filter((item) => !item.draft && item.use === "사용")
        .filter((item) => activeContractPrice(order.vendor, item.code) != null)
        .filter((item) => {
          if (!needle) return true;
          return (item.code + " " + item.name + " " + (item.spec || "")).toLowerCase().includes(needle);
        })
        .sort((a, b) => String(a.code).localeCompare(String(b.code)))
        .slice(0, 40);
    }

    function openList(text) {
      if (!order.vendor) {
        matches = [];
        active = -1;
        list.replaceChildren(el("div", { class: "lookup-empty" }, "협력사를 먼저 선택하세요."));
        placeLookupList(input, list);
        list.hidden = false;
        return;
      }
      matches = queryItems(text);
      active = matches.length ? 0 : -1;
      paintOptions();
    }

    function pickItem(item) {
      line.code = item.code;
      input.value = item.code;
      applyOrderLineItem(order, line);
      closeList();
      syncListRow(order);
      paintDetail();
      renderStatus();
      const qtyInput = $("composite").querySelector(
        '.line-scroll input[data-index="' + index + '"][data-key="qty"]'
      );
      if (qtyInput) qtyInput.focus();
    }

    function moveActive(step) {
      if (!matches.length) return;
      active = (active + step + matches.length) % matches.length;
      paintOptions();
      const option = list.querySelector('.lookup-option[data-index="' + active + '"]');
      if (option) option.scrollIntoView({ block: "nearest" });
    }

    input.addEventListener("focus", () => openList(input.value));
    input.addEventListener("input", () => {
      line.code = String(input.value || "").trim();
      openList(input.value);
      renderStatus();
    });
    input.addEventListener("keydown", (event) => {
      if (event.key === "ArrowDown") {
        event.preventDefault();
        if (list.hidden) openList(input.value);
        else moveActive(1);
        return;
      }
      if (event.key === "ArrowUp") {
        event.preventDefault();
        if (!list.hidden) moveActive(-1);
        return;
      }
      if (event.key === "Enter") {
        if (!list.hidden && active >= 0 && matches[active]) {
          event.preventDefault();
          pickItem(matches[active]);
        }
        return;
      }
      if (event.key === "Escape") closeList();
    });
    input.addEventListener("blur", () => {
      window.setTimeout(() => {
        closeList();
        const code = normalizeItemCode(input.value);
        input.value = code;
        line.code = code;
        applyOrderLineItem(order, line);
        const tr = input.closest("tr");
        if (tr) {
          const nameInput = tr.querySelector('input[data-key="name"]');
          const specInput = tr.querySelector('input[data-key="spec"]');
          const unitInput = tr.querySelector('input[data-key="unit"]');
          const priceInput = tr.querySelector('input[data-key="price"]');
          const amountCell = tr.querySelector("[data-amount]");
          if (nameInput) nameInput.value = line.name || "";
          if (specInput) specInput.value = line.spec || "";
          if (unitInput) unitInput.value = line.unit || "";
          if (priceInput) priceInput.value = line.price == null ? "" : String(line.price);
          if (amountCell) amountCell.textContent = money(lineAmount(line));
        }
        const lines = $("composite").querySelector(".line-scroll");
        if (lines) updateOrderFoot(lines, order);
        syncListRow(order);
        renderStatus();
      }, 120);
    });

    root.append(input, list);
    return root;
  }
  function stateNode(value) {
    return el("span", { class: "state " + stateClass(value) }, value || "");
  }
  function stateClass(value) {
    if (["확정", "적용중", "승인", "사용", "등록", "인증", "관리자", "담당", "승인자"].includes(value)) return "ok";
    if (["승인대기", "검토완료", "변경요청", "검토", "미인증"].includes(value)) return "wait";
    if (["취소", "반려", "중지"].includes(value)) return "stop";
    if (["종료"].includes(value)) return "mute";
    return "";
  }
  function canEdit(record) {
    if (supplier) return state.module === "prices" && record.status === "적용중";
    if (state.module === "orders") return record.status === "작성";
    if (state.module === "prices") return !!record.draft;
    if (state.module === "items") return true;
    if (state.module === "products") return true;
    if (state.module === "sales") return true;
    if (state.module === "vendors") return true;
    if (state.module === "accounts") return true;
    if (state.module === "reqbox") {
      const row = selectedRequisition();
      return !!(row && isPurchaseViewer() && row.status === "부서승인");
    }
    if (state.module === "requisitions") {
      const row = selectedRequisition();
      if (!row) return false;
      return isReqOnly() && state.buyerRole === "buyer" && (row.draft || row.status === "작성" || row.status === "반려");
    }
    return false;
  }
  function selectedRecord() {
    if (state.module === "orders") return selectedOrder();
    if (state.module === "prices") return selectedPrice();
    if (state.module === "items") return selectedItem();
    if (state.module === "products") return selectedProduct();
    if (state.module === "sales") {
      if (state.salesView === "weeks") {
        return ediWeekBoard().rows.find((row) => rowId(row) === state.selectedId) || null;
      }
      if (state.salesView === "compare") {
        return compareVisibleProducts(ediCompareBoard()).find((row) => rowId(row) === state.selectedId) || null;
      }
      if (state.salesView === "orders") return selectedSalesOrder();
      if (state.salesView === "projects") return selectedProject();
      if (state.salesView === "revisions") return selectedRevision();
      return selectedLocation();
    }
    if (state.module === "vendors") return selectedVendor();
    if (state.module === "accounts") return selectedAccount();
    if (isReqModule()) return selectedRequisition();
    return null;
  }
  function selectedProduct() {
    return data.products.find((product) => (product.draft ? product.tempId : product.code) === state.selectedId) || null;
  }
  function selectedRevision() {
    return data.products.find((product) => {
      if ((product.draft ? product.tempId : product.code) !== state.selectedId) return false;
      return !!(product._revision || String(product.prev_code || "").trim());
    }) || null;
  }
  function selectedLocation() {
    return data.locations.find((row) => (row.draft ? row.tempId : row.code) === state.selectedId) || null;
  }
  function selectedProject() {
    return data.projects.find((row) => (row.draft ? row.tempId : row.code) === state.selectedId) || null;
  }

  function newRevision() {
    const current = selectedRevision();
    if (current && current.draft && !String(current.code || "").trim()) {
      const input = $("composite").querySelector('[data-field="code"]');
      if (input) input.focus();
      return;
    }
    const defaultCompany = (data.companies.find((row) => row.code === "GMS") || data.companies[0] || {}).name || "지엠에스이모빌리티(주)";
    const product = {
      tempId: "PREV-" + productSeq++,
      code: "",
      name: "",
      company: defaultCompany,
      project: "",
      prev_code: "",
      lineage: [],
      unit: "EA",
      note: "",
      use: "사용",
      draft: true,
      _revision: true
    };
    data.products.unshift(product);
    state.filters = {};
    renderCriteria();
    state.selectedId = product.tempId;
    renderWorkspace();
    toast("설변 등록: 설변코드와 원제품코드를 입력한 뒤 저장하세요.");
    const input = $("composite").querySelector('[data-field="code"]');
    if (input) input.focus();
  }

  function saveRevision() {
    const product = selectedRevision();
    if (!product) return;
    const code = normalizeItemCode(product.code);
    if (!code) {
      toast("설변 제품코드를 입력하세요.");
      return;
    }
    if (code.length > 20 || !/^[A-Z0-9]+(?:-[A-Z0-9]+)*$/.test(code)) {
      toast("제품코드는 영문 대문자, 숫자, 하이픈만 20자 이내로 입력하세요.");
      return;
    }
    const prevCode = normalizeItemCode(product.prev_code);
    if (!prevCode) {
      toast("원제품코드를 선택하세요.");
      return;
    }
    if (prevCode === code) {
      toast("설변코드와 원제품코드가 같습니다.");
      return;
    }
    if (!data.products.some((row) => !row.draft && row.code === prevCode)) {
      toast("원제품코드가 제품정보에 없습니다.");
      return;
    }
    if (data.products.some((other) => other !== product && !other.draft && normalizeItemCode(other.code) === code)) {
      toast("이미 있는 제품코드입니다.");
      return;
    }
    const name = String(product.name || "").trim();
    if (!name) {
      toast("제품명을 입력하세요.");
      return;
    }
    if (!product.company) {
      toast("소속 회사를 선택하세요.");
      return;
    }
    const creating = !!product.draft;
    const payload = {
      code: code,
      name: name,
      prev_code: prevCode,
      company: product.company,
      project: String(product.project || "").trim(),
      unit: product.unit || "EA",
      note: String(product.note || "").trim(),
      use: product.use || "사용",
      // 서버는 BOM이 비어 있을 때만 원제품 BOM을 채운다.
      copy_bom: creating
    };
    const path = creating ? "/sales-revisions" : "/sales-revisions/" + encodeURIComponent(product.code);
    fetch(apiBase() + path, {
      method: creating ? "POST" : "PATCH",
      headers: authHeaders(true),
      body: JSON.stringify(payload)
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "설변을 저장하지 못했습니다.");
        applySaved(product, body);
        product._revision = true;
        // 제품 목록과 동기화
        return fetchList("/products").then((products) => {
          const drafts = data.products.filter((row) => row.draft);
          data.products = drafts.concat(products || []);
          data.boms = data.boms || {};
          state.selectedId = (body.record && body.record.code) || code;
          renderWorkspace();
          toast(creating ? "설변품을 등록했습니다." : "설변품을 수정했습니다.");
        });
      })
      .catch((error) => toast(error.message || "설변을 저장하지 못했습니다."));
  }

  function setRevisionUse(next) {
    const product = selectedRevision();
    if (!product || product.draft) return;
    if (product.use === next) return;
    fetch(apiBase() + "/sales-revisions/" + encodeURIComponent(product.code), {
      method: "PATCH",
      headers: authHeaders(true),
      body: JSON.stringify({
        code: product.code,
        name: product.name,
        prev_code: product.prev_code,
        company: product.company,
        project: product.project || "",
        unit: product.unit || "EA",
        note: product.note || "",
        use: next,
        copy_bom: false
      })
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "사용 여부를 바꾸지 못했습니다.");
        applySaved(product, body);
        toast(next === "중지" ? "사용 중지로 바꿨습니다." : "사용으로 바꿨습니다.");
      })
      .catch((error) => toast(error.message || "사용 여부를 바꾸지 못했습니다."));
  }

  function setSalesView(view) {
    state.salesView = normalizeSalesView(view);
    state.filters = {};
    syncNavTree();
    renderCriteria();
    state.selectedId = firstId(filtered());
    renderCommand();
    renderWorkspace();
  }

  function currentWeekStartMs() {
    const now = new Date();
    const day = now.getDay(); // 0=일
    const mondayOffset = day === 0 ? -6 : 1 - day;
    const monday = new Date(now.getFullYear(), now.getMonth(), now.getDate() + mondayOffset);
    return Date.UTC(monday.getFullYear(), monday.getMonth(), monday.getDate());
  }

  function formatWeekStartMs(ms) {
    const d = new Date(ms);
    return String(d.getUTCMonth() + 1).padStart(2, "0") + "/"
      + String(d.getUTCDate()).padStart(2, "0") + "/"
      + String(d.getUTCFullYear()).slice(-2);
  }

  function ediWeekBoardSig() {
    const locSig = data.locations
      .filter((row) => !row.draft && row.code)
      .map((row) => String(row.code || "").toUpperCase() + "=" + String(row.address || ""))
      .join(";");
    return String(currentWeekStartMs()) + "|" + locSig + "|" + data.salesOrders
      .filter((row) => !row.draft && row.doc_no)
      .map((row) => [row.id || "", row.doc_no, row.ship_to_code || "", (row.lines || []).length].join(":"))
      .join("|");
  }

  function shipToLocationName(code, fallback) {
    const key = String(code || "").trim().toUpperCase();
    if (key) {
      const loc = data.locations.find((row) => !row.draft && String(row.code || "").toUpperCase() === key);
      if (loc && String(loc.address || "").trim()) return String(loc.address).trim();
    }
    return String(fallback || code || "").trim();
  }

  function productNameByCode(code, fallback) {
    const key = String(code || "").trim().toUpperCase();
    if (key) {
      const product = data.products.find((row) => !row.draft && String(row.code || "").toUpperCase() === key);
      if (product && String(product.name || "").trim()) return String(product.name).trim();
    }
    return String(fallback || "").trim();
  }

  function ediWeekBoard() {
    const sig = ediWeekBoardSig();
    if (data._ediWeekBoard && data._ediWeekBoard.sig === sig) return data._ediWeekBoard;
    const minWeekMs = currentWeekStartMs();
    // 저장 전 초안 제외 + 입고처별 최신 등록본만 사용 (이전 릴리즈 잔여 주차 혼입 방지)
    const latestByShip = new Map();
    data.salesOrders
      .filter((row) => !row.draft && String(row.doc_no || "").trim())
      .slice()
      .sort((a, b) => Number(a.id || 0) - Number(b.id || 0))
      .forEach((order) => {
        latestByShip.set(order.ship_to_code || "", order);
      });
    const orders = Array.from(latestByShip.values());
    const partMap = new Map();
    const weekSet = new Set();
    orders.forEach((order) => {
      const ship = order.ship_to_code || "";
      const shipName = shipToLocationName(ship, order.ship_to_address || "");
      (order.lines || []).forEach((line) => {
        const part = String(line.part_number || "").trim();
        const week = toMondayWeekStart(line.week_start || "");
        if (!part || !week) return;
        // 지난 주차 제외 (이번 주 월요일 미만)
        if (parseWeekStart(week) < minWeekMs) return;
        weekSet.add(week);
        const key = part + "\t" + ship;
        const partName = productNameByCode(part, line.part_name || "");
        let row = partMap.get(key);
        if (!row) {
          row = {
            part_number: part,
            part_name: partName,
            ship_to_code: ship,
            ship_to_name: shipName,
            ship_to_address: order.ship_to_address || "",
            company: order.company || "",
            doc_no: order.doc_no,
            weekQty: {}
          };
          partMap.set(key, row);
        } else if (partName) {
          row.part_name = partName;
        }
        const prev = row.weekQty[week];
        row.weekQty[week] = {
          qty: Number(line.qty || 0) + (prev ? Number(prev.qty || 0) : 0),
          forecast_type: line.forecast_type || (prev && prev.forecast_type) || ""
        };
      });
    });
    const weeks = Array.from(weekSet).sort((a, b) => parseWeekStart(a) - parseWeekStart(b));
    const rows = Array.from(partMap.values()).sort((a, b) => {
      const partCmp = a.part_number.localeCompare(b.part_number);
      if (partCmp) return partCmp;
      return (a.ship_to_code || "").localeCompare(b.ship_to_code || "");
    });
    data._ediWeekBoard = { sig: sig, weeks: weeks, rows: rows };
    return data._ediWeekBoard;
  }

  function ediCompareBoardSig() {
    return ediWeekBoardSig();
  }

  function compareVisibleProducts(board) {
    const filters = state.filters || {};
    const q = String(filters.q || "").toLowerCase();
    return (board.products || []).filter((product) => {
      if (state.compareOnlyDiff && !product.has_change) return false;
      if (filters.company && filters.company !== "전체" && product.company !== filters.company) return false;
      const hay = [product.part_number, product.part_name, product.ship_to_name, product.ship_to_code, product.company, product.prev_doc, product.curr_doc].join(" ").toLowerCase();
      if (q && !hay.includes(q)) return false;
      return true;
    });
  }

  function compareQtyText(value) {
    if (value == null || value === "") return "";
    return qty(value);
  }

  function formatWeekIso(week) {
    const ms = parseWeekStart(toMondayWeekStart(week));
    if (!ms) return week || "";
    const d = new Date(ms);
    return d.getUTCFullYear() + "-"
      + String(d.getUTCMonth() + 1).padStart(2, "0") + "-"
      + String(d.getUTCDate()).padStart(2, "0");
  }

  function buildWeekExcelTable(board, products) {
    // 해외출하 스케줄 엑셀 양식: 주차 행 × 품번(고객사) 열
    const qtyColPx = 140;
    const weekColPx = 110;
    const table = el("table", { class: "grid week-excel" });
    table.style.width = String(weekColPx + products.length * qtyColPx) + "px";
    const colgroup = el("colgroup");
    colgroup.append(el("col", { class: "week-excel-week", style: "width:" + weekColPx + "px" }));
    products.forEach(() => {
      colgroup.append(el("col", { class: "week-excel-qty", style: "width:" + qtyColPx + "px" }));
    });
    table.append(colgroup);

    const head = el("thead");
    const rowPn = el("tr");
    rowPn.append(el("th", { class: "week-excel-week" }, "품번"));
    products.forEach((product) => {
      const label = "PN " + product.part_number
        + (product.part_name ? "\n(" + product.part_name + ")" : "");
      rowPn.append(el("th", { class: "week-excel-pn" }, label));
    });
    head.append(rowPn);

    const rowCust = el("tr");
    rowCust.append(el("th", { class: "week-excel-week" }, "고객사"));
    products.forEach((product) => {
      rowCust.append(el("th", { class: "week-excel-loc" }, product.ship_to_name || product.ship_to_code || product.company || ""));
    });
    head.append(rowCust);

    const rowQty = el("tr");
    rowQty.append(el("th", { class: "week-excel-week" }, "Week(주차)"));
    products.forEach(() => {
      rowQty.append(el("th", { class: "num week-excel-qty" }, "수량"));
    });
    head.append(rowQty);
    table.append(head);

    const body = el("tbody");
    const totals = products.map(() => 0);
    (board.weeks || []).forEach((week) => {
      const tr = el("tr");
      tr.append(el("td", { class: "week-excel-week" }, formatWeekIso(week)));
      products.forEach((product, index) => {
        const cell = product.weekQty && product.weekQty[week];
        const value = cell ? Number(cell.qty || 0) : 0;
        if (value) totals[index] += value;
        tr.append(el("td", { class: "num week-excel-qty" }, value ? qty(value) : ""));
      });
      body.append(tr);
    });
    table.append(body);

    const foot = el("tfoot");
    const sum = el("tr");
    sum.append(el("td", { class: "week-excel-week" }, "합계"));
    totals.forEach((total) => {
      sum.append(el("td", { class: "num week-excel-qty" }, total ? qty(total) : ""));
    });
    foot.append(sum);
    table.append(foot);
    return table;
  }

  function buildCompareExcelTable(board, products) {
    const qtyColPx = 76;
    const weekColPx = 90;
    const groupPx = qtyColPx * 3;
    const table = el("table", { class: "grid compare-excel" });
    // 고정 폭: 제품명 길이로 제품별 차이 컬럼이 달라지지 않게
    table.style.width = String(weekColPx + products.length * groupPx) + "px";
    const colgroup = el("colgroup");
    colgroup.append(el("col", { class: "compare-week", style: "width:" + weekColPx + "px" }));
    products.forEach(() => {
      colgroup.append(el("col", { class: "compare-qty", style: "width:" + qtyColPx + "px" }));
      colgroup.append(el("col", { class: "compare-qty", style: "width:" + qtyColPx + "px" }));
      colgroup.append(el("col", { class: "compare-qty", style: "width:" + qtyColPx + "px" }));
    });
    table.append(colgroup);

    const head = el("thead");
    const rowPn = el("tr");
    rowPn.append(el("th", { rowspan: "3", class: "compare-week" }, "Week"));
    products.forEach((product) => {
      const label = (product.part_name ? product.part_name + " " : "") + "PN " + product.part_number;
      rowPn.append(el("th", { colspan: "3", class: "compare-pn" }, label));
    });
    head.append(rowPn);

    const rowLoc = el("tr");
    products.forEach((product) => {
      rowLoc.append(el("th", { colspan: "3", class: "compare-loc" }, product.ship_to_name || product.ship_to_code || ""));
    });
    head.append(rowLoc);

    const rowDate = el("tr");
    products.forEach((product) => {
      rowDate.append(el("th", { class: "num compare-qty" }, product.prev_date || "전주"));
      rowDate.append(el("th", { class: "num compare-qty" }, product.curr_date || "이번주"));
      rowDate.append(el("th", { class: "num compare-qty" }, "차이"));
    });
    head.append(rowDate);
    table.append(head);

    const body = el("tbody");
    const totals = products.map(() => ({ prev: 0, curr: 0, diff: 0 }));
    board.weeks.forEach((week) => {
      const tr = el("tr");
      tr.append(el("td", { class: "compare-week" }, week));
      products.forEach((product, index) => {
        const cell = (board.cells[product.key] && board.cells[product.key][week]) || {};
        const prevQty = cell.prev_qty;
        const currQty = cell.curr_qty;
        const diff = (currQty == null ? 0 : Number(currQty)) - (prevQty == null ? 0 : Number(prevQty));
        if (prevQty != null) totals[index].prev += Number(prevQty);
        if (currQty != null) totals[index].curr += Number(currQty);
        totals[index].diff += diff;
        const diffClass = "num compare-qty" + (diff > 0 ? " state ok" : diff < 0 ? " state stop" : "");
        tr.append(el("td", { class: "num compare-qty" }, compareQtyText(prevQty)));
        tr.append(el("td", { class: "num compare-qty" }, compareQtyText(currQty)));
        tr.append(el("td", { class: diffClass }, diff === 0 && prevQty == null && currQty == null ? "" : ((diff > 0 ? "+" : "") + qty(diff))));
      });
      body.append(tr);
    });
    table.append(body);

    const foot = el("tfoot");
    const sum = el("tr");
    sum.append(el("td", { class: "compare-week" }, "합계"));
    totals.forEach((total) => {
      const diffClass = "num compare-qty" + (total.diff > 0 ? " state ok" : total.diff < 0 ? " state stop" : "");
      sum.append(el("td", { class: "num compare-qty" }, qty(total.prev)));
      sum.append(el("td", { class: "num compare-qty" }, qty(total.curr)));
      sum.append(el("td", { class: diffClass }, (total.diff > 0 ? "+" : "") + qty(total.diff)));
    });
    foot.append(sum);
    table.append(foot);
    return table;
  }

  function ediCompareBoard() {
    const sig = ediCompareBoardSig();
    if (data._ediCompareBoard && data._ediCompareBoard.sig === sig) return data._ediCompareBoard;
    // 지난주·이번주 + 이번주 이후, 모두 월요일 기준 주차
    const thisWeekMs = currentWeekStartMs();
    const lastWeekMs = thisWeekMs - 7 * 24 * 60 * 60 * 1000;
    const weekSet = new Set([formatWeekStartMs(lastWeekMs), formatWeekStartMs(thisWeekMs)]);
    const byShip = new Map();
    data.salesOrders
      .filter((row) => !row.draft && row.doc_no)
      .slice()
      .sort((a, b) => Number(a.id || 0) - Number(b.id || 0))
      .forEach((order) => {
        const ship = order.ship_to_code || "";
        if (!byShip.has(ship)) byShip.set(ship, []);
        byShip.get(ship).push(order);
      });

    const products = [];
    const cells = {};

    byShip.forEach((list, ship) => {
      const curr = list[list.length - 1];
      const prev = list.length > 1 ? list[list.length - 2] : null;
      const shipName = shipToLocationName(ship, curr.ship_to_address || (prev && prev.ship_to_address) || "");
      const company = curr.company || (prev && prev.company) || "";
      const collect = (order) => {
        const map = new Map();
        if (!order) return map;
        (order.lines || []).forEach((line) => {
          const part = String(line.part_number || "").trim();
          const week = toMondayWeekStart(line.week_start || "");
          if (!part || !week) return;
          const weekMs = parseWeekStart(week);
          // 지난주 미만(더 과거)만 제외 → 지난주·이번주·이후 포함
          if (weekMs < lastWeekMs) return;
          weekSet.add(week);
          const key = part + "\t" + week;
          const row = map.get(key) || { qty: 0, part_name: productNameByCode(part, line.part_name || "") };
          row.qty += Number(line.qty || 0);
          const partName = productNameByCode(part, line.part_name || "");
          if (partName) row.part_name = partName;
          map.set(key, row);
        });
        return map;
      };
      const prevMap = collect(prev);
      const currMap = collect(curr);
      const partSet = new Set();
      prevMap.forEach((_v, key) => partSet.add(key.split("\t")[0]));
      currMap.forEach((_v, key) => partSet.add(key.split("\t")[0]));
      Array.from(partSet).sort().forEach((part) => {
        const key = part + "|" + ship;
        let hasChange = false;
        const partCells = {};
        const localWeeks = new Set();
        prevMap.forEach((_v, mapKey) => {
          if (mapKey.startsWith(part + "\t")) localWeeks.add(mapKey.split("\t")[1]);
        });
        currMap.forEach((_v, mapKey) => {
          if (mapKey.startsWith(part + "\t")) localWeeks.add(mapKey.split("\t")[1]);
        });
        // 지난주·이번주는 데이터 없어도 행에 포함되도록 전역 weeks에서 채움
        Array.from(localWeeks).forEach((week) => {
          const mapKey = part + "\t" + week;
          const p = prevMap.get(mapKey);
          const c = currMap.get(mapKey);
          if (!p && !c) return;
          const prevQty = p ? p.qty : null;
          const currQty = c ? c.qty : null;
          if (prevQty !== currQty) hasChange = true;
          partCells[week] = {
            prev_qty: prevQty,
            curr_qty: currQty,
            diff: (currQty == null ? 0 : currQty) - (prevQty == null ? 0 : prevQty)
          };
        });
        const partName = (() => {
          const weeksLocal = Array.from(localWeeks);
          for (let i = 0; i < weeksLocal.length; i += 1) {
            const mapKey = part + "\t" + weeksLocal[i];
            const hit = currMap.get(mapKey) || prevMap.get(mapKey);
            if (hit && hit.part_name) return hit.part_name;
          }
          return productNameByCode(part, "");
        })();
        products.push({
          key: key,
          part_number: part,
          part_name: partName,
          ship_to_code: ship,
          ship_to_name: shipName,
          company: company,
          prev_doc: prev ? prev.doc_no : "",
          curr_doc: curr.doc_no || "",
          prev_date: prev ? normalizeWeekStart(prev.release_date || "") || "전주" : "전주",
          curr_date: normalizeWeekStart(curr.release_date || "") || "이번주",
          has_change: hasChange
        });
        cells[key] = partCells;
      });
    });

    const weeks = Array.from(weekSet).sort((a, b) => parseWeekStart(a) - parseWeekStart(b));
    products.sort((a, b) => {
      const partCmp = a.part_number.localeCompare(b.part_number);
      if (partCmp) return partCmp;
      return (a.ship_to_code || "").localeCompare(b.ship_to_code || "");
    });
    data._ediCompareBoard = { sig: sig, weeks: weeks, products: products, cells: cells };
    return data._ediCompareBoard;
  }

  function selectedSalesOrder() {
    return data.salesOrders.find((row) => (row.draft ? row.tempId : row.doc_no) === state.selectedId) || null;
  }

  function newLocation() {
    const current = selectedLocation();
    if (current && current.draft && !String(current.code || "").trim()) {
      const input = $("composite").querySelector('[data-field="code"]');
      if (input) input.focus();
      return;
    }
    const defaultCompany = (data.companies.find((row) => row.code === "GMS") || data.companies[0] || {}).name || "지엠에스이모빌리티(주)";
    const location = {
      tempId: "LNEW-" + locationSeq++,
      code: "",
      address: "",
      company: defaultCompany,
      loc_type: "Ship To",
      note: "",
      use: "사용",
      draft: true
    };
    data.locations.unshift(location);
    state.filters = {};
    renderCriteria();
    state.selectedId = location.tempId;
    renderWorkspace();
    toast("입고처 등록을 열었습니다. Code와 Address를 입력하세요.");
    const input = $("composite").querySelector('[data-field="code"]');
    if (input) input.focus();
  }

  function saveLocation() {
    const location = selectedLocation();
    if (!location) return;
    const code = String(location.code || "").trim().toUpperCase();
    if (!code) {
      toast("Code를 입력하세요.");
      return;
    }
    if (code.length > 40) {
      toast("Code는 40자 이내로 입력하세요.");
      return;
    }
    if (data.locations.some((other) => other !== location && String(other.code || "").toUpperCase() === code)) {
      toast("이미 있는 입고처 코드입니다.");
      return;
    }
    const address = String(location.address || "").trim();
    if (!address) {
      toast("Address를 입력하세요.");
      return;
    }
    const creating = !!location.draft;
    const payload = {
      code: code,
      address: address,
      company: location.company || "GMS",
      loc_type: location.loc_type || "Ship To",
      note: String(location.note || "").trim(),
      use: location.use || "사용"
    };
    const path = creating ? "/receiving-locations" : "/receiving-locations/" + encodeURIComponent(location.code);
    fetch(apiBase() + path, {
      method: creating ? "POST" : "PATCH",
      headers: authHeaders(true),
      body: JSON.stringify(payload)
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "입고처를 저장하지 못했습니다.");
        applySaved(location, body);
        toast(creating ? "입고처를 등록했습니다." : "입고처를 수정했습니다.");
      })
      .catch((error) => toast(error.message || "입고처를 저장하지 못했습니다."));
  }

  function setLocationUse(next) {
    const location = selectedLocation();
    if (!location || location.draft) return;
    if (location.use === next) return;
    fetch(apiBase() + "/receiving-locations/" + encodeURIComponent(location.code), {
      method: "PATCH",
      headers: authHeaders(true),
      body: JSON.stringify({
        code: location.code,
        address: location.address,
        company: location.company || "GMS",
        loc_type: location.loc_type || "Ship To",
        note: location.note || "",
        use: next
      })
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "사용 여부를 바꾸지 못했습니다.");
        applySaved(location, body);
        toast(next === "중지" ? "사용 중지로 바꿨습니다." : "사용으로 바꿨습니다.");
      })
      .catch((error) => toast(error.message || "사용 여부를 바꾸지 못했습니다."));
  }

  function deleteLocation() {
    const location = selectedLocation();
    if (!location || location.draft) return;
    confirmNotice("입고처 " + location.code + " 를 삭제할까요?", () => {
      fetch(apiBase() + "/receiving-locations/" + encodeURIComponent(location.code), {
        method: "DELETE",
        headers: authHeaders(false)
      })
        .then(async (response) => {
          const body = await response.json().catch(() => ({}));
          if (!response.ok) throw new Error(body.message || "입고처를 삭제하지 못했습니다.");
          data.locations = data.locations.filter((row) => row !== location);
          if (body.audit) data.audit.unshift(body.audit);
          state.selectedId = firstId(filtered());
          renderWorkspace();
          toast("입고처를 삭제했습니다.");
        })
        .catch((error) => toast(error.message || "입고처를 삭제하지 못했습니다."));
    }, "삭제");
  }

  function newProject() {
    const current = selectedProject();
    if (current && current.draft && !String(current.name || "").trim()) {
      const input = $("composite").querySelector('[data-field="name"]');
      if (input) input.focus();
      return;
    }
    const defaultCompany = (data.companies.find((row) => row.code === "GMS") || data.companies[0] || {}).name || "지엠에스이모빌리티(주)";
    const project = {
      tempId: "PJNEW-" + projectSeq++,
      code: "",
      name: "",
      company: defaultCompany,
      note: "",
      use: "사용",
      draft: true
    };
    data.projects.unshift(project);
    state.filters = {};
    renderCriteria();
    state.selectedId = project.tempId;
    renderWorkspace();
    toast("프로젝트 등록을 열었습니다. 프로젝트명을 입력하세요.");
    const input = $("composite").querySelector('[data-field="name"]');
    if (input) input.focus();
  }

  function saveProject() {
    const project = selectedProject();
    if (!project) return;
    const name = String(project.name || "").trim();
    if (!name) {
      toast("프로젝트명을 입력하세요.");
      return;
    }
    if (data.projects.some((other) => other !== project && String(other.name || "").trim().toLowerCase() === name.toLowerCase())) {
      toast("이미 있는 프로젝트명입니다.");
      return;
    }
    const creating = !!project.draft;
    let code = String(project.code || "").trim().toUpperCase();
    if (creating && !code) code = "";
    if (creating && code && !/^PJ-\d{4}$/.test(code)) {
      toast("프로젝트 코드는 PJ-0001 형식으로 입력하세요.");
      return;
    }
    const payload = {
      code: code,
      name: name,
      company: project.company || "GMS",
      note: String(project.note || "").trim(),
      use: project.use || "사용"
    };
    const path = creating ? "/sales-projects" : "/sales-projects/" + encodeURIComponent(project.code);
    fetch(apiBase() + path, {
      method: creating ? "POST" : "PATCH",
      headers: authHeaders(true),
      body: JSON.stringify(payload)
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "프로젝트를 저장하지 못했습니다.");
        applySaved(project, body);
        toast(creating ? "프로젝트를 등록했습니다." : "프로젝트를 수정했습니다.");
      })
      .catch((error) => toast(error.message || "프로젝트를 저장하지 못했습니다."));
  }

  function setProjectUse(next) {
    const project = selectedProject();
    if (!project || project.draft) return;
    if (project.use === next) return;
    fetch(apiBase() + "/sales-projects/" + encodeURIComponent(project.code), {
      method: "PATCH",
      headers: authHeaders(true),
      body: JSON.stringify({
        code: project.code,
        name: project.name,
        company: project.company || "GMS",
        note: project.note || "",
        use: next
      })
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "사용 여부를 바꾸지 못했습니다.");
        applySaved(project, body);
        toast(next === "중지" ? "사용 중지로 바꿨습니다." : "사용으로 바꿨습니다.");
      })
      .catch((error) => toast(error.message || "사용 여부를 바꾸지 못했습니다."));
  }

  function deleteProject() {
    const project = selectedProject();
    if (!project || project.draft) return;
    confirmNotice("프로젝트 " + project.code + " (" + project.name + ") 를 삭제할까요?", () => {
      fetch(apiBase() + "/sales-projects/" + encodeURIComponent(project.code), {
        method: "DELETE",
        headers: authHeaders(false)
      })
        .then(async (response) => {
          const body = await response.json().catch(() => ({}));
          if (!response.ok) throw new Error(body.message || "프로젝트를 삭제하지 못했습니다.");
          data.projects = data.projects.filter((row) => row !== project);
          if (body.audit) data.audit.unshift(body.audit);
          state.selectedId = firstId(filtered());
          renderWorkspace();
          toast("프로젝트를 삭제했습니다.");
        })
        .catch((error) => toast(error.message || "프로젝트를 삭제하지 못했습니다."));
    }, "삭제");
  }

  function normalizeWeekStart(raw) {
    const text = String(raw || "").trim();
    const m = text.match(/^(\d{1,2})\/(\d{1,2})\/(\d{2})$/);
    if (!m) return text;
    return String(Number(m[1])).padStart(2, "0") + "/" + String(Number(m[2])).padStart(2, "0") + "/" + m[3];
  }

  function parseWeekStart(raw) {
    const text = normalizeWeekStart(raw);
    const m = text.match(/^(\d{1,2})\/(\d{1,2})\/(\d{2})$/);
    if (!m) return 0;
    return Date.UTC(2000 + Number(m[3]), Number(m[1]) - 1, Number(m[2]));
  }

  function toMondayWeekStart(raw) {
    // 어떤 요일이든 그 주(월~일)의 월요일로 맞춤
    const ms = parseWeekStart(raw);
    if (!ms) return normalizeWeekStart(raw);
    const d = new Date(ms);
    const day = d.getUTCDay(); // 0=일
    const offset = day === 0 ? -6 : 1 - day;
    return formatWeekStartMs(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate() + offset));
  }

  function setSalesOrderLineView(view) {
    const order = selectedSalesOrder();
    if (!order || order.draft) return;
    order._lineView = view === "changes" ? "changes" : "lines";
    paintDetail();
    renderCommand();
  }

  function discardSalesOrderDrafts(keepId) {
    data.salesOrders = data.salesOrders.filter((row) => {
      if (!row.draft) return true;
      return keepId && row.tempId === keepId;
    });
  }

  function newSalesOrder() {
    // 초안은 목록에 안 나오고, 저장 전까지 1건만 오른쪽 입력용으로 유지
    discardSalesOrderDrafts();
    const order = {
      tempId: "SONEW-" + salesOrderSeq++,
      doc_no: "",
      ship_to_code: "",
      ship_to_address: "",
      company: "",
      original_name: "",
      note: "",
      lines: [],
      changes: [],
      part_count: 0,
      line_count: 0,
      draft: true
    };
    data.salesOrders.unshift(order);
    state.filters = {};
    renderCriteria();
    state.selectedId = order.tempId;
    renderWorkspace();
    toast("EDI등록: Material Release/DELFOR PDF를 선택한 뒤 저장하세요.");
  }

  function saveSalesOrder() {
    const order = selectedSalesOrder();
    if (!order || !order.draft) return;
    if (!order._file) {
      toast("PDF 파일을 선택하세요.");
      return;
    }
    const body = new FormData();
    body.append("file", order._file, order._file.name);
    body.append("note", String(order.note || "").trim());
    fetch(apiBase() + "/sales-orders/upload", {
      method: "POST",
      headers: authHeaders(false),
      body: body
    })
      .then(async (response) => {
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(payload.message || "EDI를 등록하지 못했습니다.");
        const saved = payload.record;
        if (!saved || !saved.doc_no) throw new Error("등록 응답에 문서번호가 없습니다.");
        // 작성 초안을 제거하고 서버 목록으로 교체(빈 행·중복 방지)
        data.salesOrders = data.salesOrders.filter((row) => row !== order && !row.draft);
        if (payload.audit) data.audit.unshift(payload.audit);
        return Promise.all([fetchList("/sales-orders"), fetchList("/receiving-locations")]).then(([salesOrders, locations]) => {
          data.salesOrders = (salesOrders || []).slice();
          data._ediWeekBoard = null;
          data._ediCompareBoard = null;
          const locationDrafts = data.locations.filter((row) => row.draft);
          data.locations = locationDrafts.concat(locations || []);
          state.selectedId = saved.doc_no;
          renderWorkspace();
          toast("EDI를 등록했습니다. 스케줄 " + (saved.line_count || 0) + "라인");
        });
      })
      .catch((error) => toast(error.message || "EDI를 등록하지 못했습니다."));
  }

  function deleteSalesOrder() {
    const order = selectedSalesOrder();
    if (!order || order.draft) return;
    confirmNotice("수주 " + order.doc_no + " 를 삭제할까요?", () => {
      fetch(apiBase() + "/sales-orders/" + encodeURIComponent(order.doc_no), {
        method: "DELETE",
        headers: authHeaders(false)
      })
        .then(async (response) => {
          const body = await response.json().catch(() => ({}));
          if (!response.ok) throw new Error(body.message || "수주를 삭제하지 못했습니다.");
          data.salesOrders = data.salesOrders.filter((row) => row !== order);
          data._ediWeekBoard = null;
          data._ediCompareBoard = null;
          if (body.audit) data.audit.unshift(body.audit);
          state.selectedId = firstId(filtered());
          renderWorkspace();
          toast("수주를 삭제했습니다.");
        })
        .catch((error) => toast(error.message || "수주를 삭제하지 못했습니다."));
    }, "삭제");
  }
  function selectedAccount() {
    return data.accounts.find((account) => (account.draft ? account.tempId : account.username) === state.selectedId) || null;
  }
  function selectedVendor() {
    return data.vendors.find((vendor) => (vendor.draft ? vendor.tempId : vendor.code) === state.selectedId) || null;
  }
  function selectedItem() {
    return data.items.find((item) => (item.draft ? item.tempId : item.code) === state.selectedId) || null;
  }
  function normalizeItemCode(value) {
    return String(value || "").trim().toUpperCase();
  }
  function fieldSelect(record, field) {
    const node = el("select", { "data-field": field.key });
    const current = field.selected != null ? String(field.selected) : String(record[field.key] || "");
    const options = field.allowEmpty ? [""].concat(field.options) : field.options.slice();
    options.forEach((option) => {
      const label = option === "" ? "선택" : option;
      node.append(el("option", { value: option }, label));
    });
    node.value = options.includes(current) ? current : "";
    node.addEventListener("change", () => {
      record[field.key] = node.value;
      if (typeof field.after === "function") field.after(record);
      syncListRow(record);
      renderStatus();
    });
    return node;
  }

  function fieldProjectLookup(record, field) {
    const root = el("div", { class: "lookup" });
    const input = el("input", {
      type: "search",
      "data-field": field.key,
      value: record[field.key] || "",
      placeholder: "프로젝트명·코드 검색 (사전 선택 또는 직접 입력)",
      autocomplete: "off"
    });
    const list = el("div", { class: "lookup-list", hidden: true });
    let active = -1;
    let matches = [];

    function closeList() {
      list.hidden = true;
      list.replaceChildren();
      active = -1;
      matches = [];
    }

    function paintList() {
      list.replaceChildren();
      if (!matches.length) {
        list.append(el("div", { class: "lookup-empty" }, "일치하는 프로젝트가 없습니다. 직접 입력도 가능합니다."));
        list.hidden = false;
        return;
      }
      matches.forEach((project, index) => {
        const label = (project.code ? project.code + "  " : "") + (project.name || "");
        const option = el("button", {
          type: "button",
          class: "lookup-option" + (index === active ? " is-active" : ""),
          "data-index": String(index)
        }, label);
        option.addEventListener("mousedown", (event) => {
          event.preventDefault();
          pickProject(project);
        });
        list.append(option);
      });
      list.hidden = false;
    }

    function queryProjects(text) {
      const needle = String(text || "").trim().toLowerCase();
      return data.projects
        .filter((project) => !project.draft && project.use !== "중지")
        .filter((project) => {
          if (!needle) return true;
          return ((project.code || "") + " " + (project.name || "")).toLowerCase().includes(needle);
        })
        .sort((a, b) => String(a.name || "").localeCompare(String(b.name || ""), "ko"))
        .slice(0, 40);
    }

    function openList(text) {
      matches = queryProjects(text);
      active = matches.length ? 0 : -1;
      paintList();
    }

    function pickProject(project) {
      record[field.key] = project.name || "";
      input.value = project.name || "";
      closeList();
      if (typeof field.after === "function") field.after(record);
      syncListRow(record);
      renderStatus();
    }

    function moveActive(step) {
      if (!matches.length) return;
      active = (active + step + matches.length) % matches.length;
      paintList();
      const option = list.querySelector('.lookup-option[data-index="' + active + '"]');
      if (option) option.scrollIntoView({ block: "nearest" });
    }

    input.addEventListener("focus", () => openList(input.value));
    input.addEventListener("input", () => {
      record[field.key] = String(input.value || "").trim();
      openList(input.value);
      syncListRow(record);
      renderStatus();
    });
    input.addEventListener("keydown", (event) => {
      if (event.key === "ArrowDown") {
        event.preventDefault();
        if (list.hidden) openList(input.value);
        else moveActive(1);
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        if (!list.hidden) moveActive(-1);
      } else if (event.key === "Enter" && !list.hidden && active >= 0 && matches[active]) {
        event.preventDefault();
        pickProject(matches[active]);
      } else if (event.key === "Escape") {
        closeList();
      }
    });
    input.addEventListener("blur", () => {
      setTimeout(() => {
        closeList();
        record[field.key] = String(input.value || "").trim();
        syncListRow(record);
        renderStatus();
      }, 120);
    });

    root.append(input, list);
    return root;
  }

  function fieldVendorLookup(record, field) {
    const root = el("div", { class: "lookup" });
    const input = el("input", {
      type: "search",
      "data-field": field.key,
      value: record[field.key] || "",
      placeholder: "협력사명·코드·분류 검색",
      autocomplete: "off"
    });
    const list = el("div", { class: "lookup-list", hidden: true });
    let active = -1;
    let matches = [];

    function closeList() {
      list.hidden = true;
      list.replaceChildren();
      active = -1;
      matches = [];
    }

    function paintList() {
      list.replaceChildren();
      if (!matches.length) {
        list.append(el("div", { class: "lookup-empty" }, "일치하는 협력사가 없습니다."));
        list.hidden = false;
        return;
      }
      matches.forEach((vendor, index) => {
        const groups = vendorGroups(vendor);
        const label = vendor.code + "  " + vendor.name + (groups.length ? "  [" + groups.join(", ") + "]" : "");
        const option = el("button", {
          type: "button",
          class: "lookup-option" + (index === active ? " is-active" : ""),
          "data-index": String(index)
        }, label);
        option.addEventListener("mousedown", (event) => {
          event.preventDefault();
          pickVendor(vendor);
        });
        list.append(option);
      });
      list.hidden = false;
    }

    function queryVendors(text) {
      const needle = String(text || "").trim().toLowerCase();
      return data.vendors
        .filter((vendor) => !vendor.draft && vendor.use === "사용")
        .filter((vendor) => {
          if (!needle) return true;
          const blob = (vendor.code + " " + vendor.name + " " + (vendor.contact || "") + " " + vendorGroups(vendor).join(" ")).toLowerCase();
          return blob.includes(needle);
        })
        .sort((a, b) => a.name.localeCompare(b.name, "ko"))
        .slice(0, 30);
    }

    function openList(text) {
      matches = queryVendors(text);
      active = matches.length ? 0 : -1;
      paintList();
    }

    function pickVendor(vendor) {
      record[field.key] = vendor.name;
      input.value = vendor.name;
      closeList();
      if (field.after) field.after(record);
      syncListRow(record);
      paintDetail();
      renderStatus();
    }

    function moveActive(step) {
      if (!matches.length) return;
      active = (active + step + matches.length) % matches.length;
      paintList();
      const option = list.querySelector('.lookup-option[data-index="' + active + '"]');
      if (option) option.scrollIntoView({ block: "nearest" });
    }

    input.addEventListener("focus", () => openList(input.value));
    input.addEventListener("input", () => {
      record[field.key] = String(input.value || "").trim();
      openList(input.value);
      syncListRow(record);
      renderStatus();
    });
    input.addEventListener("keydown", (event) => {
      if (event.key === "ArrowDown") {
        event.preventDefault();
        if (list.hidden) openList(input.value);
        else moveActive(1);
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        if (!list.hidden) moveActive(-1);
      } else if (event.key === "Enter" && !list.hidden && active >= 0 && matches[active]) {
        event.preventDefault();
        pickVendor(matches[active]);
      } else if (event.key === "Escape") {
        closeList();
      }
    });
    input.addEventListener("blur", () => {
      setTimeout(closeList, 120);
    });

    root.append(input, list);
    return root;
  }

  function fieldItemLookup(record, field) {
    const root = el("div", { class: "lookup" });
    const input = el("input", {
      type: "search",
      "data-field": field.key,
      value: record[field.key] || "",
      placeholder: "코드·품목명·규격 검색",
      autocomplete: "off"
    });
    const list = el("div", { class: "lookup-list", hidden: true });
    let active = -1;
    let matches = [];

    function closeList() {
      list.hidden = true;
      list.replaceChildren();
      active = -1;
      matches = [];
    }

    function paintList() {
      list.replaceChildren();
      if (!matches.length) {
        list.append(el("div", { class: "lookup-empty" }, "일치하는 품목이 없습니다."));
        list.hidden = false;
        return;
      }
      matches.forEach((item, index) => {
        const label = item.code + "  " + item.name + (item.spec ? "  / " + item.spec : "") + (item.unit ? "  [" + item.unit + "]" : "");
        const option = el("button", {
          type: "button",
          class: "lookup-option" + (index === active ? " is-active" : ""),
          "data-index": String(index)
        }, label);
        option.addEventListener("mousedown", (event) => {
          event.preventDefault();
          pickItem(item);
        });
        list.append(option);
      });
      list.hidden = false;
    }

    function queryItems(text) {
      const needle = String(text || "").trim().toLowerCase();
      return data.items
        .filter((item) => !item.draft && (item.use === "사용" || item.code === record.code))
        .filter((item) => {
          if (!needle) return true;
          return (item.code + " " + item.name + " " + (item.spec || "")).toLowerCase().includes(needle);
        })
        .sort((a, b) => String(a.code).localeCompare(String(b.code)))
        .slice(0, 40);
    }

    function openList(text) {
      matches = queryItems(text);
      active = matches.length ? 0 : -1;
      paintList();
    }

    function pickItem(item) {
      record.code = item.code;
      input.value = item.code;
      applyPriceItem(record);
      syncListRow(record);
      closeList();
      paintDetail();
      renderStatus();
      const next = $("composite").querySelector('.detail-pane [data-field="price"]');
      if (next) next.focus();
    }

    function moveActive(step) {
      if (!matches.length) return;
      active = (active + step + matches.length) % matches.length;
      paintList();
      const option = list.querySelector('.lookup-option[data-index="' + active + '"]');
      if (option) option.scrollIntoView({ block: "nearest" });
    }

    input.addEventListener("focus", () => openList(input.value));
    input.addEventListener("input", () => {
      record.code = String(input.value || "").trim();
      openList(input.value);
      syncListRow(record);
      renderStatus();
    });
    input.addEventListener("keydown", (event) => {
      if (event.key === "ArrowDown") {
        event.preventDefault();
        if (list.hidden) openList(input.value);
        else moveActive(1);
        return;
      }
      if (event.key === "ArrowUp") {
        event.preventDefault();
        if (!list.hidden) moveActive(-1);
        return;
      }
      if (event.key === "Enter") {
        if (!list.hidden && active >= 0 && matches[active]) {
          event.preventDefault();
          pickItem(matches[active]);
        }
        return;
      }
      if (event.key === "Escape") {
        closeList();
      }
    });
    input.addEventListener("blur", () => {
      window.setTimeout(() => {
        closeList();
        const code = normalizeItemCode(input.value);
        input.value = code;
        record.code = code;
        applyPriceItem(record);
        syncListRow(record);
        paintTab();
        renderStatus();
        const nameInput = $("composite").querySelector('.detail-pane [data-field="name"]');
        const specInput = $("composite").querySelector('.detail-pane [data-field="spec"]');
        const unitInput = $("composite").querySelector('.detail-pane [data-field="unit"]');
        if (nameInput) nameInput.value = record.name || "";
        if (specInput) specInput.value = record.spec || "";
        if (unitInput) unitInput.value = record.unit || "";
      }, 120);
    });

    root.append(input, list);
    return root;
  }
  function fieldInputAttrs(record, field, editable) {
    const attrs = {
      value: field.key === "password"
        ? (record.password || "")
        : (editable && field.date ? show(record[field.key]) : fieldText(record, field, editable)),
      readonly: editable ? null : "readonly",
      "data-field": field.key
    };
    if (editable && field.date) attrs.type = "date";
    if (field.key === "password") {
      attrs.type = "password";
      attrs.autocomplete = "new-password";
      attrs.placeholder = record.draft ? "8자 이상" : "변경 시에만 입력";
    }
    if (editable && field.money) attrs.inputMode = "decimal";
    if (editable && field.biz) {
      attrs.inputMode = "numeric";
      attrs.maxLength = "12";
      attrs.placeholder = "000-00-00000";
    }
    return attrs;
  }
  function selectedOrder() {
    return data.orders.find((order) => (order.draft ? order.tempId : order.id) === state.selectedId) || null;
  }
  function selectedPrice() { return data.prices.find((price) => price.id === state.selectedId) || null; }
  function lineRecords(record) {
    if (state.module === "orders") return record.lines;
    if (state.module === "prices") return record.history;
    if (state.module === "products") {
      if (state.productView === "bom") return productBomLines(record);
      return [{
        note: record.draft
          ? "신규 제품은 제품코드·제품명·소속 회사를 넣고 저장하세요. 저장 후 BOM 탭에서 자재를 구성합니다."
          : "이 제품은 " + (record.company || "소속 회사") + " 생산품입니다. BOM 버튼으로 자재·소요량을 관리합니다."
      }];
    }
    if (state.module === "sales") {
      if (state.salesView === "orders") {
        if (record.draft) {
          return [{ note: "GM Material Release 또는 DMAX/Hengst DELFOR PDF를 선택한 뒤 저장하면 수주 스케줄이 등록됩니다." }];
        }
        if (record._lineView === "changes") return record.changes || [];
        return record.lines || [];
      }
      if (state.salesView === "projects") {
        return [{
          note: record.draft
            ? "프로젝트명을 입력하고 저장하세요. 코드는 비우면 PJ-0001 형식으로 자동 부여됩니다."
            : "프로젝트 " + (record.code || "") + " / " + (record.name || "")
        }];
      }
      if (state.salesView === "revisions") {
        return [{
          note: record.draft
            ? "설변코드·원제품코드를 넣고 저장하세요. BOM이 없으면 원제품 BOM을 자동 복사합니다."
            : "설변 " + (record.code || "") + " ← " + (record.prev_code || "") + (Array.isArray(record.lineage) && record.lineage.length ? " / " + record.lineage.join(" → ") : "")
        }];
      }
      return [{
        note: record.draft
          ? "GM/GMS 발주서 Location의 Code·Address를 등록합니다."
          : "입고처 " + (record.code || "") + " / " + (record.address || "")
      }];
    }
    if (state.module === "vendors") return data.prices.filter((price) => price.vendor === record.name && !price.draft);
    if (state.module === "accounts") {
      return [{
        note: record.draft
          ? "신규 계정은 아이디·이름·역할·비밀번호를 넣고 저장하세요."
          : "비밀번호를 바꾸려면 비밀번호란에 새 값을 넣거나 비밀번호 변경을 누르세요. 담당·승인자는 각각 사용 중 계정이 하나 이상 필요합니다."
      }];
    }
    return contractsFor(record.code);
  }
  function contractsFor(code) {
    return data.prices.filter((price) => price.code === code && !price.draft && (!supplier || supplierOwns(price.vendor)));
  }
  function rowId(row) {
    if (state.module === "orders") return row.draft ? row.tempId : row.id;
    if (state.module === "prices") return row.id;
    if (state.module === "items") return row.draft ? row.tempId : row.code;
    if (state.module === "products") return row.draft ? row.tempId : row.code;
    if (state.module === "sales") {
      if (state.salesView === "weeks") return (row.part_number || "") + "|" + (row.ship_to_code || "");
      if (state.salesView === "compare") return row.key || ((row.part_number || "") + "|" + (row.ship_to_code || ""));

      if (state.salesView === "orders") return row.draft ? row.tempId : row.doc_no;
      return row.draft ? row.tempId : row.code;
    }
    if (state.module === "vendors") return row.draft ? row.tempId : row.code;
    if (state.module === "accounts") return row.draft ? row.tempId : row.username;
    if (isReqModule()) return row.draft ? row.tempId : row.id;
    return row.at + row.target;
  }
  function firstId(rows) { return rows.length ? rowId(rows[0]) : ""; }
  function orderAmount(order) { return order.lines.reduce((sum, line) => sum + lineAmount(line), 0); }
  function lineAmount(line) { return Math.round(Number(line.qty || 0) * Number(line.price || 0)); }
  function orderBlob(order) {
    return (order.id + order.vendor + order.lines.map((line) => line.code + line.name).join("")).toLowerCase();
  }
  function mondayOf(dateObj) {
    const d = new Date(dateObj.getFullYear(), dateObj.getMonth(), dateObj.getDate());
    const day = d.getDay();
    const diff = day === 0 ? -6 : 1 - day;
    d.setDate(d.getDate() + diff);
    return d;
  }

  function formatIsoDate(dateObj) {
    const y = dateObj.getFullYear();
    const m = String(dateObj.getMonth() + 1).padStart(2, "0");
    const d = String(dateObj.getDate()).padStart(2, "0");
    return y + "-" + m + "-" + d;
  }

  // 한국 공휴일(설·추석·대체·선거·임시 포함). 토·일은 isKoreaRedDay에서 별도 처리.
  const KR_HOLIDAYS = new Set([
    "2024-01-01", "2024-02-09", "2024-02-10", "2024-02-11", "2024-02-12",
    "2024-03-01", "2024-05-01", "2024-05-05", "2024-05-06", "2024-05-15",
    "2024-06-06", "2024-08-15", "2024-09-16", "2024-09-17", "2024-09-18",
    "2024-10-03", "2024-10-09", "2024-12-25",
    "2025-01-01", "2025-01-27", "2025-01-28", "2025-01-29", "2025-01-30",
    "2025-03-01", "2025-03-03", "2025-05-01", "2025-05-05", "2025-05-06",
    "2025-06-03", "2025-06-06", "2025-08-15", "2025-10-03", "2025-10-05",
    "2025-10-06", "2025-10-07", "2025-10-08", "2025-10-09", "2025-12-25",
    "2026-01-01", "2026-02-16", "2026-02-17", "2026-02-18", "2026-03-01",
    "2026-03-02", "2026-05-01", "2026-05-05", "2026-05-24", "2026-05-25",
    "2026-06-03", "2026-06-06", "2026-07-17", "2026-08-15", "2026-08-17",
    "2026-09-24", "2026-09-25", "2026-09-26", "2026-10-03", "2026-10-05",
    "2026-10-09", "2026-12-25",
    "2027-01-01", "2027-02-06", "2027-02-07", "2027-02-08", "2027-02-09",
    "2027-03-01", "2027-05-01", "2027-05-03", "2027-05-05", "2027-05-13",
    "2027-06-06", "2027-07-17", "2027-07-19", "2027-08-15", "2027-08-16",
    "2027-09-14", "2027-09-15", "2027-09-16", "2027-10-03", "2027-10-04",
    "2027-10-09", "2027-10-11", "2027-12-25", "2027-12-27",
    "2028-01-01", "2028-01-26", "2028-01-27", "2028-01-28", "2028-03-01",
    "2028-04-12", "2028-05-01", "2028-05-02", "2028-05-05", "2028-06-06",
    "2028-07-17", "2028-08-15", "2028-10-02", "2028-10-03", "2028-10-04",
    "2028-10-05", "2028-10-09", "2028-12-25",
    "2029-01-01", "2029-02-12", "2029-02-13", "2029-02-14", "2029-03-01",
    "2029-05-01", "2029-05-05", "2029-05-07", "2029-05-20", "2029-05-21",
    "2029-06-06", "2029-07-17", "2029-08-15", "2029-09-21", "2029-09-22",
    "2029-09-23", "2029-09-24", "2029-10-03", "2029-10-09", "2029-12-25",
    "2030-01-01", "2030-02-02", "2030-02-03", "2030-02-04", "2030-02-05",
    "2030-03-01", "2030-03-27", "2030-05-01", "2030-05-05", "2030-05-06",
    "2030-05-09", "2030-06-06", "2030-06-12", "2030-07-17", "2030-08-15",
    "2030-09-11", "2030-09-12", "2030-09-13", "2030-10-03", "2030-10-09",
    "2030-12-25"
  ]);

  function parseBoardDay(day) {
    const text = String(day || "").slice(0, 10);
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
    if (!m) return null;
    return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  }

  function isKoreaRedDay(day) {
    const d = parseBoardDay(day);
    if (!d || Number.isNaN(d.getTime())) return false;
    const wd = d.getDay();
    if (wd === 0 || wd === 6) return true;
    return KR_HOLIDAYS.has(formatIsoDate(d));
  }

  function boardDayHeader(day) {
    const label = String(day).slice(5).replace("-", "/");
    return el("th", { class: isKoreaRedDay(day) ? "day-off" : null }, label);
  }

  function ensureClosingMonth() {
    if (state.closingMonth) return;
    const now = new Date();
    const y = now.getFullYear();
    const m = String(now.getMonth() + 1).padStart(2, "0");
    state.closingMonth = y + "-" + m;
  }

  function ensureMaterialRange() {
    if (state.materialFrom && state.materialTo) return;
    applyMaterialWeekRange(0, 13);
  }

  function applyMaterialWeekRange(weekOffset, spanDays) {
    const monday = mondayOf(today);
    monday.setDate(monday.getDate() + (Number(weekOffset) || 0) * 7);
    // 주차별 날짜(월)부터 이후 5일 배분이 보이도록 그 월요일부터 시작
    const start = new Date(monday.getFullYear(), monday.getMonth(), monday.getDate());
    const end = new Date(monday.getFullYear(), monday.getMonth(), monday.getDate());
    end.setDate(end.getDate() + (spanDays == null ? 6 : Number(spanDays)));
    state.materialFrom = formatIsoDate(start);
    state.materialTo = formatIsoDate(end);
  }

  function materialProjectNames() {
    const names = {};
    data.products.forEach((row) => {
      if (row.draft || row.use === "중지") return;
      const project = String(row.project || "").trim();
      if (!project) return;
      names[project] = true;
    });
    (data.projects || []).forEach((row) => {
      if (row.draft || row.use === "중지") return;
      const project = String(row.name || "").trim();
      if (project) names[project] = true;
    });
    return Object.keys(names).sort((a, b) => a.localeCompare(b, "ko"));
  }

  function materialDirtyKey(productCode, rowKey, day) {
    return [state.materialProject || "", productCode || "", rowKey || "", day || ""].join("|");
  }

  function filteredMaterialProducts(board) {
    const q = String((state.filters && state.filters.q) || "").trim().toLowerCase();
    return (board.products || []).filter((row) => {
      if (!q) return true;
      const lineage = Array.isArray(row.lineage) ? row.lineage.join(" ") : "";
      return [row.code, row.name, lineage, row.project].join(" ").toLowerCase().includes(q);
    });
  }

  function materialCellQty(product, rowKey, day) {
    const dirtyKey = materialDirtyKey(product.code, rowKey, day);
    if (Object.prototype.hasOwnProperty.call(state.materialDirty, dirtyKey)) {
      return state.materialDirty[dirtyKey];
    }
    const values = (product.values && product.values[rowKey]) || {};
    return values[day] == null || values[day] === "" ? "" : values[day];
  }

  function materialRowTotal(product, rowKey, days) {
    let sum = 0;
    days.forEach((day) => {
      const raw = materialCellQty(product, rowKey, day);
      const n = Number(raw);
      if (!Number.isNaN(n)) sum += n;
    });
    return sum;
  }

  function recalcMaterialVendorStock(product, days) {
    if (!product.values) product.values = {};
    let running = 0;
    const stock = {};
    days.forEach((day) => {
      const out = Number(materialCellQty(product, "transfer_out", day) || 0);
      const good = Number(materialCellQty(product, "return_good", day) || 0);
      const defect = Number(materialCellQty(product, "return_defect", day) || 0);
      running += out - good - defect;
      stock[day] = running;
    });
    product.values.vendor_stock = stock;
  }

  function loadMaterialBoard(announce) {
    ensureMaterialRange();
    const project = state.materialProject || materialProjectNames()[0] || "";
    state.materialProject = project;
    if (!project) {
      state.materialBoard = null;
      state.materialDirty = {};
      state.materialMetaDirty = {};
      paintList();
      renderCommand();
      renderStatus();
      if (announce) toast("제품정보에 프로젝트가 있는 제품이 없습니다.");
      return;
    }
    const params = new URLSearchParams({
      project: project,
      from: state.materialFrom,
      to: state.materialTo
    });
    fetch(apiBase() + "/materials/board?" + params.toString(), { headers: authHeaders(false) })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "소재 보드를 불러오지 못했습니다.");
        state.materialBoard = body;
        state.materialDirty = {};
        state.materialMetaDirty = {};
        paintList();
        renderCommand();
        renderStatus();
        if (announce) {
          const ediNote = body.edi_synced_cells ? " · EDI출하 " + body.edi_synced_cells + "칸" : "";
          const planNote = body.assembly_plan_synced_cells ? " · 발주배분 " + body.assembly_plan_synced_cells + "칸" : "";
          const defectNote = body.smd_defect_synced_cells ? " · SMD불량 " + body.smd_defect_synced_cells + "칸" : "";
          toast((body.project || project) + " · 제품 " + ((body.products || []).length) + "건" + ediNote + planNote + defectNote);
        }
      })
      .catch((error) => {
        state.materialBoard = null;
        paintList();
        renderCommand();
        toast(error.message || "소재 보드를 불러오지 못했습니다.");
      });
  }

  function saveMaterialBoard() {
    const board = state.materialBoard;
    if (!board) return;
    const cells = Object.keys(state.materialDirty).map((key) => {
      const parts = key.split("|");
      return {
        project: parts[0],
        product_code: parts[1],
        row_key: parts[2],
        day: parts[3],
        qty: Number(state.materialDirty[key] || 0)
      };
    });
    const metas = Object.keys(state.materialMetaDirty).map((code) => ({
      project: board.project,
      product_code: code,
      pack_qty: Number(state.materialMetaDirty[code] || 0),
      note: ""
    }));
    if (!cells.length && !metas.length) {
      toast("변경된 내용이 없습니다.");
      return;
    }
    const tasks = [];
    if (cells.length) {
      tasks.push(
        fetch(apiBase() + "/materials/cells", {
          method: "PUT",
          headers: authHeaders(true),
          body: JSON.stringify({ cells: cells })
        }).then(async (response) => {
          const body = await response.json().catch(() => ({}));
          if (!response.ok) throw new Error(body.message || "수량 저장에 실패했습니다.");
          return body;
        })
      );
    }
    metas.forEach((meta) => {
      tasks.push(
        fetch(apiBase() + "/materials/meta", {
          method: "PUT",
          headers: authHeaders(true),
          body: JSON.stringify(meta)
        }).then(async (response) => {
          const body = await response.json().catch(() => ({}));
          if (!response.ok) throw new Error(body.message || "메타 저장에 실패했습니다.");
          return body;
        })
      );
    });
    Promise.all(tasks)
      .then(() => {
        toast("소재 수량을 저장했습니다.");
        loadMaterialBoard(false);
      })
      .catch((error) => toast(error.message || "소재 저장에 실패했습니다."));
  }

  function ensurePsiRange() {
    if (state.psiFrom && state.psiTo) return;
    applyPsiWeekRange(0, 13);
  }

  function applyPsiWeekRange(weekOffset, spanDays) {
    const start = mondayOf(today);
    start.setDate(start.getDate() + (Number(weekOffset) || 0) * 7);
    const end = new Date(start.getFullYear(), start.getMonth(), start.getDate());
    end.setDate(end.getDate() + (spanDays == null ? 6 : Number(spanDays)));
    state.psiFrom = formatIsoDate(start);
    state.psiTo = formatIsoDate(end);
  }

  function psiDirtyKey(partNo, rowKey, day) {
    return [state.psiProject || "", partNo || "", rowKey || "", day || ""].join("|");
  }

  function filteredPsiItems(board) {
    const q = String((state.filters && state.filters.q) || "").trim().toLowerCase();
    return (board.items || []).filter((row) => {
      if (!q) return true;
      const used = (row.products_used || []).map((p) => [p.product_code, p.product_name].join(" ")).join(" ");
      return [row.part_no, row.vendor_name, row.spec, row.note, used].join(" ").toLowerCase().includes(q);
    });
  }

  function psiCellQty(item, rowKey, day) {
    const dirtyKey = psiDirtyKey(item.part_no, rowKey, day);
    if (Object.prototype.hasOwnProperty.call(state.psiDirty, dirtyKey)) return state.psiDirty[dirtyKey];
    const values = (item.values && item.values[rowKey]) || {};
    return values[day] == null || values[day] === "" ? "" : values[day];
  }

  function psiRowTotal(item, rowKey, days) {
    let sum = 0;
    days.forEach((day) => {
      const n = Number(psiCellQty(item, rowKey, day));
      if (!Number.isNaN(n)) sum += n;
    });
    return sum;
  }

  function recalcPsiStock(item, days, template) {
    if (!item.values) item.values = {};
    const opening = Object.prototype.hasOwnProperty.call(state.psiMetaDirty, item.part_no)
      ? Number(state.psiMetaDirty[item.part_no] || 0)
      : Number(item.opening_stock || 0);
    let running = opening;
    const stock = {};
    days.forEach((day) => {
      const inbound = Number(psiCellQty(item, "inbound", day) || 0);
      if (template === "bev3") {
        const good = Number(psiCellQty(item, "good_use", day) || 0);
        const defect = Number(psiCellQty(item, "defect_use", day) || 0);
        running += inbound - good - defect;
      } else {
        const use = Number(psiCellQty(item, "use", day) || 0);
        running += inbound - use;
      }
      stock[day] = running;
    });
    item.values.stock = stock;
  }

  function loadPsiBoard(announce) {
    ensurePsiRange();
    const project = state.psiProject || materialProjectNames()[0] || "";
    state.psiProject = project;
    if (!project) {
      state.psiBoard = null;
      state.psiDirty = {};
      state.psiMetaDirty = {};
      state.psiSelectedPart = "";
      paintList();
      renderCommand();
      renderStatus();
      if (announce) toast("제품정보에 프로젝트가 있는 제품이 없습니다.");
      return;
    }
    const params = new URLSearchParams({
      project: project,
      from: state.psiFrom,
      to: state.psiTo
    });
    fetch(apiBase() + "/psi/board?" + params.toString(), { headers: authHeaders(false) })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "PSI 보드를 불러오지 못했습니다.");
        state.psiBoard = body;
        state.psiDirty = {};
        state.psiMetaDirty = {};
        const parts = new Set((body.items || []).map((row) => row.part_no));
        if (!parts.has(state.psiSelectedPart)) state.psiSelectedPart = "";
        paintList();
        renderCommand();
        renderStatus();
        if (announce) toast((body.project || project) + " · 자재 " + ((body.items || []).length) + "건");
      })
      .catch((error) => {
        state.psiBoard = null;
        state.psiSelectedPart = "";
        paintList();
        renderCommand();
        toast(error.message || "PSI 보드를 불러오지 못했습니다.");
      });
  }

  function savePsiBoard() {
    const board = state.psiBoard;
    if (!board) return;
    const cells = Object.keys(state.psiDirty).map((key) => {
      const parts = key.split("|");
      return {
        project: parts[0],
        part_no: parts[1],
        row_key: parts[2],
        day: parts[3],
        qty: Number(state.psiDirty[key] || 0)
      };
    });
    const metas = Object.keys(state.psiMetaDirty).map((partNo) => {
      const item = (board.items || []).find((row) => row.part_no === partNo) || {};
      return {
        project: board.project,
        part_no: partNo,
        vendor_name: item.vendor_name || "",
        spec: item.spec || "",
        opening_stock: Number(state.psiMetaDirty[partNo] || 0),
        sort_order: item.sort_order || 0,
        note: item.note || ""
      };
    });
    if (!cells.length && !metas.length) {
      toast("변경된 내용이 없습니다.");
      return;
    }
    const tasks = [];
    if (cells.length) {
      tasks.push(
        fetch(apiBase() + "/psi/cells", {
          method: "PUT",
          headers: authHeaders(true),
          body: JSON.stringify({ cells: cells })
        }).then(async (response) => {
          const body = await response.json().catch(() => ({}));
          if (!response.ok) throw new Error(body.message || "수량 저장에 실패했습니다.");
          return body;
        })
      );
    }
    metas.forEach((meta) => {
      tasks.push(
        fetch(apiBase() + "/psi/items", {
          method: "POST",
          headers: authHeaders(true),
          body: JSON.stringify(meta)
        }).then(async (response) => {
          const body = await response.json().catch(() => ({}));
          if (!response.ok) throw new Error(body.message || "기초재고 저장에 실패했습니다.");
          return body;
        })
      );
    });
    Promise.all(tasks)
      .then(() => {
        toast("PSI를 저장했습니다.");
        loadPsiBoard(false);
      })
      .catch((error) => toast(error.message || "PSI 저장에 실패했습니다."));
  }

  function isPsiSubsidiaryItem(item) {
    if (!item || item.draft) return false;
    if ((item.use || "") !== "사용") return false;
    if (String(item.group || "").trim() !== "양산품") return false;
    return String(item.division || "").includes("부자재");
  }

  function markPsiMetaDirty(item) {
    if (!item || !item.part_no) return;
    if (!Object.prototype.hasOwnProperty.call(state.psiMetaDirty, item.part_no)) {
      state.psiMetaDirty[item.part_no] = Number(item.opening_stock || 0);
    }
  }

  function closePsiAddModal() {
    const modal = $("psi-add-modal");
    if (modal) modal.hidden = true;
  }

  function ensurePsiAddModal() {
    let modal = $("psi-add-modal");
    if (modal && $("psi-add-list")) return modal;
    if (modal) modal.remove();
    modal = el("div", { class: "group-modal", id: "psi-add-modal", hidden: true });
    const card = el("div", {
      class: "group-card",
      role: "dialog",
      "aria-modal": "true",
      "aria-labelledby": "psi-add-modal-title",
      style: "width:min(560px,94vw);"
    });
    const head = el("div", { class: "group-head" });
    head.append(
      el("h2", { id: "psi-add-modal-title" }, "PSI 부자재 추가"),
      el("button", { type: "button", class: "btn", id: "psi-add-modal-close" }, "닫기")
    );
    const search = el("input", {
      id: "psi-add-search",
      type: "search",
      placeholder: "양산품·부자재 코드/품명/규격 검색",
      autocomplete: "off"
    });
    const hint = el(
      "p",
      { class: "group-hint" },
      "품목그룹 양산품 · 구분이 부자재인 품목만 추가할 수 있습니다. 이미 등록된 항목은 목록에서 제외됩니다."
    );
    const list = el("div", { class: "group-list", id: "psi-add-list" });
    card.append(head, search, hint, list);
    modal.append(card);
    document.body.append(modal);
    $("psi-add-modal-close").addEventListener("click", closePsiAddModal);
    modal.addEventListener("click", (event) => {
      if (event.target === modal) closePsiAddModal();
    });
    search.addEventListener("input", () => paintPsiAddList());
    return modal;
  }

  function psiAddCandidates(needle) {
    const project = state.psiProject || "";
    const registered = new Set(
      ((state.psiBoard && state.psiBoard.items) || []).map((row) => String(row.part_no || "").trim().toUpperCase())
    );
    const q = String(needle || "").trim().toLowerCase();
    return data.items
      .filter((item) => isPsiSubsidiaryItem(item))
      .filter((item) => !registered.has(String(item.code || "").trim().toUpperCase()))
      .filter((item) => {
        if (!q) return true;
        return (item.code + " " + item.name + " " + (item.spec || "") + " " + (item.division || ""))
          .toLowerCase()
          .includes(q);
      })
      .sort((a, b) => String(a.code).localeCompare(String(b.code)))
      .slice(0, 80)
      .map((item) => {
        const contractVendor = (data.prices || []).find(
          (price) =>
            !price.draft &&
            String(price.code || "").toUpperCase() === String(item.code || "").toUpperCase() &&
            ["적용중", "검토완료", "승인대기", "작성"].indexOf(price.status) >= 0
        );
        return {
          code: item.code,
          name: item.name || "",
          spec: item.spec || item.name || "",
          division: item.division || "",
          vendor_name: contractVendor ? contractVendor.vendor || "" : "",
          project: project
        };
      });
  }

  function paintPsiAddList() {
    const list = $("psi-add-list");
    const search = $("psi-add-search");
    if (!list) return;
    list.replaceChildren();
    const rows = psiAddCandidates(search ? search.value : "");
    if (!rows.length) {
      list.append(el("div", { class: "lookup-empty" }, "추가할 양산품·부자재가 없습니다."));
      return;
    }
    rows.forEach((row) => {
      const line = el("div", { class: "group-row", style: "justify-content:space-between;" });
      const label = el(
        "div",
        { style: "flex:1;min-width:0;font-size:13px;" },
        el("div", {}, row.code + "  " + (row.name || "")),
        el(
          "div",
          { style: "color:#5a6f82;font-size:12px;" },
          (row.vendor_name ? row.vendor_name + " · " : "") + (row.spec || row.division || "")
        )
      );
      const btn = el("button", { type: "button", class: "btn primary" }, "추가");
      btn.addEventListener("click", () => submitPsiAddItem(row));
      line.append(label, btn);
      list.append(line);
    });
  }

  function submitPsiAddItem(row) {
    const project = state.psiProject || row.project || "";
    if (!project || !row.code) {
      toast("프로젝트와 PART NO가 필요합니다.");
      return;
    }
    fetch(apiBase() + "/psi/items", {
      method: "POST",
      headers: authHeaders(true),
      body: JSON.stringify({
        project: project,
        part_no: row.code,
        vendor_name: String(row.vendor_name || "").trim(),
        spec: String(row.spec || "").trim(),
        opening_stock: 0
      })
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "부자재를 추가하지 못했습니다.");
        toast(row.code + " 부자재를 추가했습니다.");
        closePsiAddModal();
        loadPsiBoard(false);
      })
      .catch((error) => toast(error.message || "부자재를 추가하지 못했습니다."));
  }

  function addPsiItem() {
    const project = state.psiProject || materialProjectNames()[0] || "";
    if (!project) {
      toast("프로젝트를 먼저 선택하세요.");
      return;
    }
    const modal = ensurePsiAddModal();
    const search = $("psi-add-search");
    if (search) search.value = "";
    paintPsiAddList();
    modal.hidden = false;
    if (search) search.focus();
  }

  function selectPsiPart(partNo) {
    const code = String(partNo || "").trim();
    if (state.psiSelectedPart === code) return;
    state.psiSelectedPart = code;
    document.querySelectorAll(".material-board tr[data-part]").forEach((tr) => {
      const on = tr.dataset.part === code;
      tr.classList.toggle("is-selected", on);
      tr.setAttribute("aria-selected", on ? "true" : "false");
    });
    renderCommand();
    renderStatus();
  }

  function deletePsiItem(partNo) {
    const project = state.psiProject || "";
    const code = String(partNo || "").trim();
    if (!project || !code) {
      toast("프로젝트와 PART NO가 필요합니다.");
      return;
    }
    if (!window.confirm(code + " 부자재를 PSI에서 삭제할까요?\n(일자 수량도 함께 삭제됩니다)")) return;
    const params = new URLSearchParams({ project: project, part_no: code });
    fetch(apiBase() + "/psi/items?" + params.toString(), {
      method: "DELETE",
      headers: authHeaders(false)
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "부자재를 삭제하지 못했습니다.");
        Object.keys(state.psiDirty).forEach((key) => {
          if (key.indexOf("|" + code + "|") >= 0) delete state.psiDirty[key];
        });
        delete state.psiMetaDirty[code];
        if (state.psiSelectedPart === code) state.psiSelectedPart = "";
        toast(code + " 부자재를 삭제했습니다.");
        loadPsiBoard(false);
      })
      .catch((error) => toast(error.message || "부자재를 삭제하지 못했습니다."));
  }

  function deleteSelectedPsiItem() {
    if (!state.psiSelectedPart) {
      toast("삭제할 자재를 선택하세요.");
      return;
    }
    deletePsiItem(state.psiSelectedPart);
  }

  function buildPsiStTables(board) {
    const stTables = board.st_tables || [];
    const goodTables = board.good_tables || [];
    if (!stTables.length && !goodTables.length) {
      return el("div", { class: "material-empty" }, "ST 소요 매핑이 없습니다. 양산품·부자재를 추가하면 ST 매핑을 맞출 수 있습니다.");
    }
    const root = el("div", { class: "psi-st-root" });
    if (stTables.length) {
      root.append(el("h3", { class: "psi-st-heading" }, "공정(ST)별 불량 소요 자재"));
      const grid = el("div", { class: "psi-st-grid" });
      stTables.forEach((table) => {
        const card = el("div", { class: "psi-st-card" });
        card.append(el("div", { class: "psi-st-title" }, table.label || table.st_key || ""));
        const tbl = el("table", { class: "grid psi-st-table" });
        const thead = el("thead");
        const head = el("tr");
        head.append(el("th", {}, "PART NO"), el("th", {}, "업체"), el("th", {}, "규격"), el("th", {}, "소요"));
        thead.append(head);
        tbl.append(thead);
        const tbody = el("tbody");
        (table.materials || []).forEach((mat) => {
          const tr = el("tr");
          tr.append(
            el("td", {}, mat.part_no || ""),
            el("td", {}, mat.vendor_name || ""),
            el("td", {}, mat.spec || ""),
            el("td", { class: "material-total" }, mat.qty_per == null ? "" : String(mat.qty_per))
          );
          tbody.append(tr);
        });
        tbl.append(tbody);
        card.append(tbl);
        grid.append(card);
      });
      root.append(grid);
    }
    if (goodTables.length) {
      root.append(el("h3", { class: "psi-st-heading" }, "양품 제품군별 소요 자재"));
      const grid = el("div", { class: "psi-st-grid" });
      goodTables.forEach((table) => {
        const card = el("div", { class: "psi-st-card" });
        card.append(el("div", { class: "psi-st-title" }, table.label || table.product || ""));
        const tbl = el("table", { class: "grid psi-st-table" });
        const thead = el("thead");
        const head = el("tr");
        head.append(el("th", {}, "PART NO"), el("th", {}, "업체"), el("th", {}, "규격"), el("th", {}, "소요"));
        thead.append(head);
        tbl.append(thead);
        const tbody = el("tbody");
        (table.materials || []).forEach((mat) => {
          const tr = el("tr");
          tr.append(
            el("td", {}, mat.part_no || ""),
            el("td", {}, mat.vendor_name || ""),
            el("td", {}, mat.spec || ""),
            el("td", { class: "material-total" }, mat.qty_per == null ? "" : String(mat.qty_per))
          );
          tbody.append(tr);
        });
        tbl.append(tbody);
        card.append(tbl);
        grid.append(card);
      });
      root.append(grid);
    }
    return root;
  }

  function buildPsiBoardTable(board, items) {
    const days = board.days || [];
    const rows = board.rows || [];
    const template = board.template || "general";
    if (!items.length) {
      return el(
        "div",
        { class: "material-empty" },
        "등록된 양산품·부자재가 없습니다. [추가]로 등록하세요."
      );
    }
    const table = el("table", { class: "grid material-board" });
    const thead = el("thead");
    const head = el("tr");
    head.append(
      el("th", { class: "material-sticky" }, "자재"),
      el("th", { class: "material-sticky-2" }, "항목"),
      el("th", {}, "합계")
    );
    days.forEach((day) => head.append(boardDayHeader(day)));
    thead.append(head);
    table.append(thead);
    const tbody = el("tbody");
    items.forEach((item) => {
      recalcPsiStock(item, days, template);
      const selected = item.part_no === state.psiSelectedPart;
      rows.forEach((rowDef, rowIndex) => {
        const tr = el("tr", {
          class: (rowDef.input ? "" : "material-calc") + (selected ? " is-selected" : ""),
          "data-part": item.part_no || "",
          "aria-selected": selected ? "true" : "false"
        });
        tr.addEventListener("click", () => selectPsiPart(item.part_no));
        if (rowIndex === 0) {
          const cell = el("td", {
            class: "material-sticky material-product",
            rowspan: String(rows.length)
          });
          const openingValue = Object.prototype.hasOwnProperty.call(state.psiMetaDirty, item.part_no)
            ? state.psiMetaDirty[item.part_no]
            : (item.opening_stock || 0);
          const vendorInput = el("input", {
            class: "psi-meta-input",
            type: "text",
            value: item.vendor_name || "",
            placeholder: "업체",
            title: item.vendor_name || "업체"
          });
          vendorInput.addEventListener("input", () => {
            item.vendor_name = vendorInput.value;
            markPsiMetaDirty(item);
            vendorInput.classList.add("is-dirty");
            vendorInput.title = vendorInput.value || "업체";
            renderCommand();
            renderStatus();
          });
          const specInput = el("input", {
            class: "psi-meta-input",
            type: "text",
            value: item.spec || "",
            placeholder: "자재명/규격",
            title: item.spec || "자재명/규격"
          });
          specInput.addEventListener("input", () => {
            item.spec = specInput.value;
            markPsiMetaDirty(item);
            specInput.classList.add("is-dirty");
            specInput.title = specInput.value || "자재명/규격";
            renderCommand();
            renderStatus();
          });
          const openingInput = el("input", {
            class: "material-pack",
            type: "number",
            step: "1",
            value: openingValue === "" || openingValue == null ? "" : String(openingValue)
          });
          openingInput.addEventListener("input", () => {
            state.psiMetaDirty[item.part_no] = openingInput.value === "" ? 0 : Number(openingInput.value || 0);
            openingInput.classList.add("is-dirty");
            recalcPsiStock(item, days, template);
            renderCommand();
            renderStatus();
          });
          cell.append(
            el("div", { class: "psi-part-no" }, item.part_no || ""),
            vendorInput,
            specInput,
            el("div", { style: "margin-top:4px;font-weight:500;" }, "기초재고 "),
            openingInput
          );
          tr.append(cell);
        }
        tr.append(el("td", { class: "material-sticky-2" }, rowDef.label || rowDef.key));
        const total = rowDef.key === "stock" ? "" : psiRowTotal(item, rowDef.key, days);
        tr.append(el("td", { class: "material-total" }, total ? String(total) : ""));
        days.forEach((day) => {
          const td = el("td", { class: "material-day" });
          const qty = psiCellQty(item, rowDef.key, day);
          if (rowDef.input) {
            const input = el("input", {
              type: "number",
              step: "1",
              value: qty === "" || qty == null ? "" : String(qty)
            });
            const dirtyKey = psiDirtyKey(item.part_no, rowDef.key, day);
            if (Object.prototype.hasOwnProperty.call(state.psiDirty, dirtyKey)) input.classList.add("is-dirty");
            input.addEventListener("input", () => {
              const next = input.value === "" ? 0 : Number(input.value || 0);
              state.psiDirty[dirtyKey] = Number.isNaN(next) ? 0 : next;
              input.classList.add("is-dirty");
              recalcPsiStock(item, days, template);
              renderCommand();
              renderStatus();
            });
            td.append(input);
          } else {
            td.textContent = qty === "" || qty == null ? "" : String(qty);
          }
          tr.append(td);
        });
        tbody.append(tr);
      });
    });
    table.append(tbody);
    return table;
  }

  function buildMaterialBoardTable(board, products) {
    const days = board.days || [];
    const rows = board.rows || [];
    if (!products.length) {
      return el("div", { class: "material-empty" }, "표시할 최신 설변/제품이 없습니다. 제품정보의 프로젝트를 확인하세요.");
    }
    const table = el("table", { class: "grid material-board" });
    const thead = el("thead");
    const head = el("tr");
    head.append(
      el("th", { class: "material-sticky" }, "제품"),
      el("th", { class: "material-sticky-2" }, "항목"),
      el("th", {}, "합계")
    );
    days.forEach((day) => head.append(boardDayHeader(day)));
    thead.append(head);
    table.append(thead);
    const tbody = el("tbody");
    products.forEach((product) => {
      recalcMaterialVendorStock(product, days);
      const blankNull = (value) => {
        const text = String(value == null ? "" : value).trim();
        return !text || text.toUpperCase() === "NULL" ? "" : text;
      };
      const lineageParts = Array.isArray(product.lineage)
        ? product.lineage.map(blankNull).filter(Boolean)
        : [];
      const lineage = lineageParts.length > 1 ? lineageParts.join(" → ") : "";
      rows.forEach((rowDef, rowIndex) => {
        const tr = el("tr", { class: rowDef.input ? "" : "material-calc" });
        if (rowIndex === 0) {
          const productCell = el("td", {
            class: "material-sticky material-product",
            rowspan: String(rows.length)
          });
          productCell.append(
            el("div", {}, blankNull(product.code)),
            el("div", {}, blankNull(product.name)),
            lineage ? el("div", { style: "font-weight:500;color:#5a6f82;font-size:11px;" }, lineage) : null
          );
          tr.append(productCell);
        }
        tr.append(el("td", { class: "material-sticky-2" }, rowDef.label || rowDef.key));
        const total = materialRowTotal(product, rowDef.key, days);
        tr.append(el("td", { class: "material-total" }, total ? String(total) : ""));
        days.forEach((day) => {
          const td = el("td", { class: "material-day" });
          const qty = materialCellQty(product, rowDef.key, day);
          if (rowDef.input) {
            const input = el("input", {
              type: "number",
              step: "1",
              value: qty === "" || qty == null ? "" : String(qty)
            });
            const dirtyKey = materialDirtyKey(product.code, rowDef.key, day);
            if (Object.prototype.hasOwnProperty.call(state.materialDirty, dirtyKey)) {
              input.classList.add("is-dirty");
            }
            input.addEventListener("input", () => {
              const next = input.value === "" ? 0 : Number(input.value || 0);
              state.materialDirty[dirtyKey] = Number.isNaN(next) ? 0 : next;
              input.classList.add("is-dirty");
              if (rowDef.key === "transfer_out" || rowDef.key === "return_good" || rowDef.key === "return_defect") {
                recalcMaterialVendorStock(product, days);
              }
              renderCommand();
              renderStatus();
            });
            td.append(input);
          } else {
            td.textContent = qty === "" || qty == null ? "" : String(qty);
          }
          tr.append(td);
        });
        tbody.append(tr);
      });
    });
    table.append(tbody);
    return table;
  }

  function ensureSmdRange() {
    if (state.smdFrom && state.smdTo) return;
    applySmdWeekRange(0, 13);
  }

  function applySmdWeekRange(weekOffset, spanDays) {
    const start = mondayOf(today);
    start.setDate(start.getDate() + (Number(weekOffset) || 0) * 7);
    const end = new Date(start.getFullYear(), start.getMonth(), start.getDate());
    end.setDate(end.getDate() + (spanDays == null ? 6 : Number(spanDays)));
    state.smdFrom = formatIsoDate(start);
    state.smdTo = formatIsoDate(end);
  }

  function smdDirtyKey(productCode, rowKey, day) {
    return [state.smdProject || "", String(state.smdStage || 1), productCode || "", rowKey || "", day || ""].join("|");
  }

  function filteredSmdProducts(board) {
    const q = String((state.filters && state.filters.q) || "").trim().toLowerCase();
    return (board.products || []).filter((row) => {
      if (!q) return true;
      const lineage = Array.isArray(row.lineage) ? row.lineage.join(" ") : "";
      return [row.code, row.name, lineage].join(" ").toLowerCase().includes(q);
    });
  }

  function smdCellQty(values, productCode, rowKey, day) {
    const dirtyKey = smdDirtyKey(productCode, rowKey, day);
    if (Object.prototype.hasOwnProperty.call(state.smdDirty, dirtyKey)) return state.smdDirty[dirtyKey];
    const map = (values && values[rowKey]) || {};
    return map[day] == null || map[day] === "" ? "" : map[day];
  }

  function smdRowTotal(values, productCode, rowKey, days) {
    let sum = 0;
    days.forEach((day) => {
      const n = Number(smdCellQty(values, productCode, rowKey, day));
      if (!Number.isNaN(n)) sum += n;
    });
    return sum;
  }

  function recalcSmdDefectTotal(product, days) {
    if (!product.values) product.values = {};
    const total = {};
    const defectKeys = (state.smdBoard && state.smdBoard.rows || [])
      .filter((row) => String(row.key || "").indexOf("defect_") === 0 && row.key !== "defect_total")
      .map((row) => row.key);
    days.forEach((day) => {
      let sum = 0;
      defectKeys.forEach((key) => {
        sum += Number(smdCellQty(product.values, product.code, key, day) || 0);
      });
      total[day] = sum;
    });
    product.values.defect_total = total;
  }

  function loadSmdBoard(announce) {
    ensureSmdRange();
    const project = state.smdProject || materialProjectNames()[0] || "";
    state.smdProject = project;
    if (!project) {
      state.smdBoard = null;
      state.smdDirty = {};
      paintList();
      renderCommand();
      renderStatus();
      if (announce) toast("제품정보에 프로젝트가 있는 제품이 없습니다.");
      return;
    }
    if (String(project).toUpperCase() !== "BEV3") state.smdStage = 1;
    const params = new URLSearchParams({
      project: project,
      stage: String(state.smdStage || 1),
      from: state.smdFrom,
      to: state.smdTo
    });
    fetch(apiBase() + "/smd/board?" + params.toString(), { headers: authHeaders(false) })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "양품 보드를 불러오지 못했습니다.");
        state.smdBoard = body;
        state.smdStage = Number(body.stage) || 1;
        state.smdDirty = {};
        paintList();
        renderCommand();
        renderStatus();
        if (announce) {
          if (Number(body.stage) === 2) toast((body.project || project) + " · 2차기입");
          else if (body.has_stage2) toast((body.project || project) + " · 1차기입 · 제품 " + ((body.products || []).length) + "건");
          else toast((body.project || project) + " · SMD · 제품 " + ((body.products || []).length) + "건");
        }
      })
      .catch((error) => {
        state.smdBoard = null;
        paintList();
        renderCommand();
        toast(error.message || "양품 보드를 불러오지 못했습니다.");
      });
  }

  function saveSmdBoard() {
    const board = state.smdBoard;
    if (!board) return;
    const cells = Object.keys(state.smdDirty).map((key) => {
      const parts = key.split("|");
      return {
        project: parts[0],
        stage: Number(parts[1] || 1),
        product_code: parts[2],
        row_key: parts[3],
        day: parts[4],
        qty: Number(state.smdDirty[key] || 0)
      };
    });
    if (!cells.length) {
      toast("변경된 내용이 없습니다.");
      return;
    }
    fetch(apiBase() + "/smd/cells", {
      method: "PUT",
      headers: authHeaders(true),
      body: JSON.stringify({ cells: cells })
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "양품 저장에 실패했습니다.");
        const psiNote = body.psi_synced_cells ? " · PSI소요 " + body.psi_synced_cells + "칸" : "";
        const defectNote = body.material_synced_cells ? " · 소재 불량 " + body.material_synced_cells + "칸" : "";
        toast("불량 수량을 저장했습니다." + psiNote + defectNote);
        loadSmdBoard(false);
      })
      .catch((error) => toast(error.message || "양품 저장에 실패했습니다."));
  }

  function buildSmdStage1Table(board, products) {
    const days = board.days || [];
    const rows = board.rows || [];
    if (!products.length) {
      return el("div", { class: "material-empty" }, "표시할 최신 설변/제품이 없습니다.");
    }
    const table = el("table", { class: "grid smd-board" });
    const thead = el("thead");
    const head = el("tr");
    head.append(el("th", { class: "smd-sticky" }, "제품"), el("th", { class: "smd-sticky-2" }, "항목"), el("th", {}, "합계"));
    days.forEach((day) => head.append(boardDayHeader(day)));
    thead.append(head);
    table.append(thead);
    const tbody = el("tbody");
    products.forEach((product) => {
      recalcSmdDefectTotal(product, days);
      const lineage = Array.isArray(product.lineage) && product.lineage.length > 1 ? product.lineage.join(" → ") : "";
      rows.forEach((rowDef, rowIndex) => {
        const tr = el("tr", { class: rowDef.input ? "" : "smd-calc" });
        if (rowIndex === 0) {
          const productCell = el("td", { class: "smd-sticky smd-product", rowspan: String(rows.length) });
          productCell.append(
            el("div", {}, product.code || ""),
            el("div", {}, product.name || ""),
            lineage ? el("div", { style: "font-weight:500;color:#5a6f82;font-size:11px;" }, lineage) : null
          );
          tr.append(productCell);
        }
        tr.append(el("td", { class: "smd-sticky-2" }, rowDef.label || rowDef.key));
        const total = smdRowTotal(product.values, product.code, rowDef.key, days);
        tr.append(el("td", { class: "smd-total" }, total ? String(total) : ""));
        days.forEach((day) => {
          const td = el("td", { class: "smd-day" });
          const qty = smdCellQty(product.values, product.code, rowDef.key, day);
          if (rowDef.input) {
            const input = el("input", { type: "number", step: "1", value: qty === "" || qty == null ? "" : String(qty) });
            const dirtyKey = smdDirtyKey(product.code, rowDef.key, day);
            if (Object.prototype.hasOwnProperty.call(state.smdDirty, dirtyKey)) input.classList.add("is-dirty");
            input.addEventListener("input", () => {
              const next = input.value === "" ? 0 : Number(input.value || 0);
              state.smdDirty[dirtyKey] = Number.isNaN(next) ? 0 : next;
              input.classList.add("is-dirty");
              if (String(rowDef.key || "").indexOf("defect_") === 0) recalcSmdDefectTotal(product, days);
              renderCommand();
              renderStatus();
            });
            td.append(input);
          } else {
            td.textContent = qty === "" || qty == null ? "" : String(qty);
          }
          tr.append(td);
        });
        tbody.append(tr);
      });
    });
    table.append(tbody);
    return table;
  }

  function buildSmdStage2Table(board) {
    const days = board.days || [];
    const groups = board.groups || [];
    const q = String((state.filters && state.filters.q) || "").trim().toLowerCase();
    const visible = groups.filter((group) => {
      if (!q) return true;
      const hay = [group.group].concat((group.products || []).map((row) => row.code + " " + row.name)).join(" ").toLowerCase();
      return hay.includes(q);
    });
    if (!visible.length) return el("div", { class: "material-empty" }, "표시할 2차기입 그룹이 없습니다.");
    const table = el("table", { class: "grid smd-board" });
    const thead = el("thead");
    const head = el("tr");
    head.append(el("th", { class: "smd-sticky" }, "품명"), el("th", { class: "smd-sticky-2" }, "조립 ST"), el("th", {}, "합계"));
    days.forEach((day) => head.append(boardDayHeader(day)));
    thead.append(head);
    table.append(thead);
    const tbody = el("tbody");
    visible.forEach((group) => {
      const rows = group.rows || [];
      const linked = (group.products || []).map((row) => row.code).join(", ");
      rows.forEach((rowDef, rowIndex) => {
        const tr = el("tr");
        if (rowIndex === 0) {
          const cell = el("td", { class: "smd-sticky smd-product", rowspan: String(rows.length) });
          cell.append(
            el("div", {}, group.group || ""),
            linked ? el("div", { style: "font-weight:500;color:#5a6f82;font-size:11px;" }, linked) : null
          );
          tr.append(cell);
        }
        tr.append(el("td", { class: "smd-sticky-2" }, rowDef.label || rowDef.key));
        const total = smdRowTotal(group.values, group.group, rowDef.key, days);
        tr.append(el("td", { class: "smd-total" }, total ? String(total) : ""));
        days.forEach((day) => {
          const td = el("td", { class: "smd-day" });
          const qty = smdCellQty(group.values, group.group, rowDef.key, day);
          const input = el("input", { type: "number", step: "1", value: qty === "" || qty == null ? "" : String(qty) });
          const dirtyKey = smdDirtyKey(group.group, rowDef.key, day);
          if (Object.prototype.hasOwnProperty.call(state.smdDirty, dirtyKey)) input.classList.add("is-dirty");
          input.addEventListener("input", () => {
            const next = input.value === "" ? 0 : Number(input.value || 0);
            state.smdDirty[dirtyKey] = Number.isNaN(next) ? 0 : next;
            input.classList.add("is-dirty");
            renderCommand();
            renderStatus();
          });
          td.append(input);
          tr.append(td);
        });
        tbody.append(tr);
      });
    });
    table.append(tbody);
    return table;
  }

  function ensurePoRange() {
    if (state.poFrom && state.poTo) return;
    const start = new Date(today.getFullYear(), today.getMonth(), 1);
    const end = new Date(today.getFullYear(), today.getMonth() + 1, 0);
    state.poFrom = formatIsoDate(start);
    state.poTo = formatIsoDate(end);
  }

  function poRangeSpan(from, to) {
    const start = parseBoardDay(from);
    const end = parseBoardDay(to);
    if (!start || !end) return -1;
    return Math.round((end.getTime() - start.getTime()) / 86400000);
  }

  function poRangeDays() {
    ensurePoRange();
    const start = parseBoardDay(state.poFrom);
    const end = parseBoardDay(state.poTo);
    if (!start || !end || end < start) return [];
    const days = [];
    const cursor = new Date(start.getTime());
    while (cursor <= end && days.length < 93) {
      days.push(formatIsoDate(cursor));
      cursor.setDate(cursor.getDate() + 1);
    }
    return days;
  }

  function poRangeTitle() {
    ensurePoRange();
    const start = parseBoardDay(state.poFrom);
    const end = parseBoardDay(state.poTo);
    if (start && end && start.getFullYear() === end.getFullYear() && start.getMonth() === end.getMonth()) {
      const last = new Date(start.getFullYear(), start.getMonth() + 1, 0).getDate();
      if (start.getDate() === 1 && end.getDate() === last) return poMonthTitle(state.poFrom.slice(0, 7));
    }
    return (state.poFrom || "") + " ~ " + (state.poTo || "") + " 구매발주서";
  }

  function poMonthTitle(month) {
    const parts = String(month || "").split("-");
    if (parts.length < 2) return "구매발주서";
    return Number(parts[0]) + "년 " + Number(parts[1]) + "월 구매발주서";
  }

  function poDayLabel(iso, days) {
    const first = days[0] || "";
    const last = days[days.length - 1] || "";
    if (first.slice(0, 7) && first.slice(0, 7) === last.slice(0, 7)) return String(Number(iso.slice(8, 10))) + "일";
    return String(Number(iso.slice(5, 7))) + "/" + String(Number(iso.slice(8, 10)));
  }

  function poWeekMap(days) {
    const order = [];
    const index = {};
    days.forEach((iso) => {
      const date = parseBoardDay(iso);
      if (!date) return;
      const key = formatIsoDate(mondayOf(date));
      if (!Object.prototype.hasOwnProperty.call(index, key)) {
        index[key] = order.length;
        order.push(key);
      }
    });
    return { order: order, index: index };
  }

  function poDayIso(month, day) {
    const parts = String(month || "").split("-");
    const year = Number(parts[0]);
    const mon = Number(parts[1]);
    if (!year || !mon) return "";
    const date = new Date(year, mon - 1, day);
    if (date.getFullYear() !== year || date.getMonth() !== mon - 1) return "";
    return formatIsoDate(date);
  }

  function poQtyText(value) {
    const raw = String(value == null ? "" : value).trim();
    if (!raw) return "";
    const num = Number(raw);
    if (!Number.isFinite(num)) return raw;
    return Math.round(num).toLocaleString("ko-KR");
  }

  function poWeekIndex(month, day) {
    const iso = poDayIso(month, day);
    if (!iso) return -1;
    const first = parseBoardDay(String(month) + "-01");
    if (!first || Number.isNaN(first.getTime())) return -1;
    const mondayOffset = (first.getDay() + 6) % 7;
    return Math.min(4, Math.floor((day - 1 + mondayOffset) / 7));
  }

  function poDirtyKey(code, kind, iso) {
    return [code || "", kind || "발주", iso || ""].join("|");
  }

  function poCellQty(code, kind, iso) {
    const key = poDirtyKey(code, kind, iso);
    if (Object.prototype.hasOwnProperty.call(state.poDirty, key)) return state.poDirty[key];
    const saved = state.poSheet && state.poSheet.cells ? state.poSheet.cells[key] : "";
    return saved == null || saved === "" ? "" : saved;
  }

  function poItemName(code) {
    const key = normalizeItemCode(code);
    if (!key) return "";
    const item = (data.items || []).find((row) => row && !row.draft && normalizeItemCode(row.code) === key);
    return item && item.name ? item.name : "";
  }

  function poCatalogRows() {
    return state.poLines || [];
  }

  function poGridRows() {
    const rows = [];
    filteredPoRows().forEach((line) => {
      const name = poItemName(line.code) || line.name || "";
      ["발주", "입고"].forEach((kind) => {
        rows.push({
          vendor: line.vendor || "",
          kind: kind,
          code: line.code || "",
          name: name
        });
      });
    });
    return rows;
  }

  function filteredPoRows() {
    const filters = state.filters || {};
    const vendor = String(filters.vendor || "").trim().toLowerCase();
    const q = String(filters.q || "").trim().toLowerCase();
    return poCatalogRows().filter((row) => {
      if (vendor && !String(row.vendor || "").toLowerCase().includes(vendor)) return false;
      if (q && !(String(row.code || "") + " " + String(row.name || "")).toLowerCase().includes(q)) return false;
      return true;
    });
  }

  function refreshPoRowSums(tr, days, code, kind) {
    const weeks = poWeekMap(days);
    const bucket = weeks.order.map(() => 0);
    let total = 0;
    days.forEach((iso) => {
      const input = tr.querySelector('input[data-day="' + iso + '"]');
      let num = 0;
      if (input) {
        num = input.value === "" ? 0 : Number(input.value);
        if (!Number.isFinite(num)) num = 0;
      } else if (code) {
        num = Number(poCellQty(code, kind, iso) || 0);
        if (!Number.isFinite(num)) num = 0;
      }
      total += num;
      const date = parseBoardDay(iso);
      if (!date) return;
      const key = formatIsoDate(mondayOf(date));
      if (Object.prototype.hasOwnProperty.call(weeks.index, key)) bucket[weeks.index[key]] += num;
    });
    const totalCell = tr.querySelector(".po-total");
    if (totalCell) totalCell.textContent = total ? poQtyText(total) : "";
    tr.querySelectorAll("[data-week]").forEach((cell) => {
      const num = bucket[Number(cell.dataset.week)] || 0;
      cell.textContent = num ? poQtyText(num) : "";
    });
  }

  function buildPoSheetTable(rows, days, editable) {
    const table = el("table", { class: "grid po-sheet" });
    const weeks = poWeekMap(days);
    const cols = el("colgroup");
    [112, 44, 100, 168].concat(days.map(() => 52), [78, 88], weeks.order.map(() => 64)).forEach((width) => {
      cols.append(el("col", { style: "width:" + width + "px" }));
    });
    table.append(cols);
    const head = el("tr");
    [
      ["협력사", "po-sticky po-c1"],
      ["구분", "po-sticky po-c2"],
      ["품번", "po-sticky po-c3"],
      ["품명", "po-sticky po-c4"]
    ].forEach((col) => head.append(el("th", { class: col[1] }, col[0])));
    days.forEach((iso) => {
      head.append(el("th", { class: "po-day" + (isKoreaRedDay(iso) ? " day-off" : "") }, poDayLabel(iso, days)));
    });
    head.append(el("th", { class: "po-tail" }, "발주 누계"));
    head.append(el("th", { class: "po-tail" }, "비고"));
    weeks.order.forEach((key, index) => head.append(el("th", { class: "po-tail" }, (index + 1) + "주차")));
    table.append(el("thead", {}, head));
    const body = el("tbody");
    rows.forEach((row) => {
      const tr = el("tr", { class: row.kind === "입고" ? "po-in" : null });
      tr.append(el("td", { class: "po-sticky po-c1" }, row.vendor || ""));
      tr.append(el("td", { class: "po-sticky po-c2" }, row.kind || "발주"));
      tr.append(el("td", { class: "po-sticky po-c3" }, row.code || ""));
      tr.append(el("td", { class: "po-sticky po-c4" }, row.name || ""));
      days.forEach((iso) => {
        const td = el("td", { class: "num po-day" });
        const qty = poCellQty(row.code, row.kind, iso);
        const shown = qty === "" || qty == null || Number(qty) === 0 ? "" : String(qty);
        if (editable && row.code) {
          const input = el("input", {
            type: "number",
            min: "0",
            step: "1",
            "data-day": iso,
            "data-code": row.code,
            "data-kind": row.kind || "발주",
            value: shown
          });
          if (Object.prototype.hasOwnProperty.call(state.poDirty, poDirtyKey(row.code, row.kind, iso))) input.classList.add("is-dirty");
          input.addEventListener("input", () => {
            const next = input.value === "" ? 0 : Number(input.value);
            state.poDirty[poDirtyKey(row.code, row.kind, iso)] = Number.isFinite(next) ? next : 0;
            input.classList.add("is-dirty");
            refreshPoRowSums(tr, days, row.code, row.kind);
            renderCommand();
          });
          td.append(input);
        } else {
          td.textContent = poQtyText(shown);
        }
        tr.append(td);
      });
      tr.append(el("td", { class: "num po-total po-tail" }, ""));
      tr.append(el("td", { class: "po-tail" }, ""));
      weeks.order.forEach((key, index) => tr.append(el("td", { class: "num po-tail", "data-week": String(index) }, "")));
      refreshPoRowSums(tr, days, row.code, row.kind);
      body.append(tr);
    });
    table.append(body);
    return table;
  }

  function poLineField(row, key) {
    if (key === "name") {
      const master = poItemName(row.code);
      if (master) row.name = master;
    }
    const input = el("input", { type: "text", "data-key": key, value: row[key] || "" });
    if (state.poLineDirty[String(row.id)]) input.classList.add("is-dirty");
    input.addEventListener("click", (event) => event.stopPropagation());
    input.addEventListener("input", () => {
      row[key] = input.value;
      if (key === "code") {
        const master = poItemName(input.value);
        if (master) {
          row.name = master;
          const nameInput = input.closest("tr") && input.closest("tr").querySelector('input[data-key="name"]');
          if (nameInput) nameInput.value = master;
        }
      }
      state.poLineDirty[String(row.id)] = true;
      input.classList.add("is-dirty");
      renderCommand();
    });
    return input;
  }

  function buildPoLineTable(rows, editable) {
    const table = el("table", { class: "grid po-lines" });
    const head = el("tr");
    ["업체", "품번", "품명"].forEach((label) => head.append(el("th", {}, label)));
    table.append(el("thead", {}, head));
    const body = el("tbody");
    rows.forEach((row) => {
      const selected = String(state.poSelected || "") === String(row.id);
      const tr = el("tr", { class: selected ? "is-selected" : null });
      if (editable) {
        tr.addEventListener("click", () => {
          state.poSelected = String(row.id);
          const host = tr.closest("tbody");
          if (!host) return;
          host.querySelectorAll("tr").forEach((node) => node.classList.remove("is-selected"));
          tr.classList.add("is-selected");
          renderCommand();
        });
        tr.append(el("td", {}, poLineField(row, "vendor")));
        tr.append(el("td", {}, poLineField(row, "code")));
        tr.append(el("td", {}, poLineField(row, "name")));
      } else {
        tr.append(el("td", {}, row.vendor || ""));
        tr.append(el("td", {}, row.code || ""));
        tr.append(el("td", {}, row.name || ""));
      }
      body.append(tr);
    });
    table.append(body);
    return table;
  }

  function beginPoItemAdd() {
    const vendor = String(state.poItemVendor || "").trim();
    if (!vendor) {
      toast("업체를 선택하세요.");
      return;
    }
    if (!poHandledItems(vendor).length) {
      toast("이 업체의 취급품목이 없습니다.");
      state.poItemAdding = false;
      paintList();
      return;
    }
    state.poItemAdding = true;
    paintList();
  }

  function confirmPoItemAdd() {
    const vendor = String(state.poItemVendor || "").trim();
    const pick = document.querySelector("[data-po-item-pick]");
    const code = pick ? String(pick.value || "").trim() : "";
    if (!vendor) {
      toast("업체를 선택하세요.");
      return;
    }
    if (!code) {
      toast("추가할 품목을 선택하세요.");
      return;
    }
    const exists = (state.poLines || []).some((row) => String(row.vendor || "").trim() === vendor && normalizeItemCode(row.code) === normalizeItemCode(code));
    if (exists) {
      toast("이미 발주품목에 있는 품목입니다.");
      return;
    }
    if (!state.poLines) state.poLines = [];
    const chosen = poHandledItems(vendor).find((item) => item.code === code);
    const row = { id: "new-" + Date.now(), vendor: vendor, code: code, name: (chosen && chosen.name) || poItemName(code) || "", isNew: true };
    state.poLines.push(row);
    state.poLineDirty[String(row.id)] = true;
    state.poSelected = String(row.id);
    state.poItemAdding = false;
    paintList();
    renderCommand();
    renderStatus();
  }

  function deletePoLine() {
    const id = String(state.poSelected || "");
    const row = (state.poLines || []).find((item) => String(item.id) === id);
    if (!row) {
      toast("삭제할 행을 선택하세요.");
      return;
    }
    if (!row.isNew) state.poDeleted.push(Number(row.id));
    delete state.poLineDirty[id];
    state.poLines = state.poLines.filter((item) => String(item.id) !== id);
    state.poSelected = "";
    paintList();
    renderCommand();
  }

  function paintPoForm(host) {
    ensurePoRange();
    const wrap = el("div");
    const days = poRangeDays();
    if (!state.poLines) {
      wrap.append(el("div", { class: "material-empty" }, "발주서를 불러오는 중입니다."));
    } else if (state.poError) {
      wrap.append(el("div", { class: "material-empty" }, state.poError));
    } else if (!days.length) {
      wrap.append(el("div", { class: "material-empty" }, "조회할 기간을 확인해 주세요."));
    } else {
      const rows = poGridRows();
      if (!rows.length) wrap.append(el("div", { class: "material-empty" }, "표시할 품목이 없습니다. 발주업체에서 업체를 추가한 뒤 발주품목을 넣으세요."));
      else wrap.append(buildPoSheetTable(rows, days, true));
    }
    host.replaceChildren(wrap);
    fitPoDayColumns();
    const meta = document.querySelector(".list-pane .cap-meta");
    if (meta) {
      const count = state.poLines ? filteredPoRows().length : 0;
      const dirty = Object.keys(state.poDirty).length;
      meta.textContent = poRangeTitle() + poNumberSuffix() + " · 발주/입고" + (days.length ? " · " + days.length + "일" : "") + (count ? " · " + count + "품목" : "") + (dirty ? " · 미저장 " + dirty : "");
    }
    if (poNumbersNeedLookup()) {
      loadPoNumbers().then(() => {
        if (!isPoFormView()) return;
        paintList();
        renderStatus();
        paintTab();
      }).catch(() => {});
    }
  }

  function poNumbersNeedLookup() {
    const pending = poVendorsInView().filter((vendor) => !poVendorNumber(vendor) && !state.poNumberMiss[poNumberCacheKey(vendor)]);
    if (!pending.length) return false;
    const failKey = [state.poFrom, state.poTo, poIssuedOn(), pending.join("\n")].join("|");
    return state.poNumberFailed !== failKey;
  }

  function poIssuedOn() {
    return formatIsoDate(today);
  }

  function poNumberCacheKey(vendor) {
    return [poIssuedOn(), state.poFrom || "", state.poTo || "", String(vendor || "").trim()].join("|");
  }

  function poVendorsInView() {
    const vendors = [];
    filteredPoRows().forEach((line) => {
      const vendor = String(line.vendor || "").trim();
      if (vendors.indexOf(vendor) < 0) vendors.push(vendor);
    });
    return vendors;
  }

  function poVendorNumber(vendor) {
    if (!state.poNumbers) return "";
    return state.poNumbers[poNumberCacheKey(vendor)] || "";
  }

  function poNumberLabel() {
    const vendors = poVendorsInView();
    const parts = [];
    vendors.forEach((vendor) => {
      const number = poVendorNumber(vendor);
      if (!number) return;
      parts.push(vendors.length > 1 && vendor ? vendor + " " + number : number);
    });
    return parts.length ? "발주번호 " + parts.join(" · ") : "";
  }

  function poNumberSuffix() {
    const label = poNumberLabel();
    return label ? " · " + label : "";
  }

  function rememberPoNumbers(issued, from, to, rows) {
    if (!state.poNumbers) state.poNumbers = {};
    if (!state.poNumberMiss) state.poNumberMiss = {};
    (rows || []).forEach((row) => {
      const vendor = String(row.vendor || "").trim();
      const number = String(row.number || "");
      const key = [issued, from, to, vendor].join("|");
      if (!number) return;
      state.poNumbers[key] = number;
      delete state.poNumberMiss[key];
    });
  }

  function loadPoNumbers() {
    ensurePoRange();
    const missing = poVendorsInView().filter((vendor) => !poVendorNumber(vendor) && !state.poNumberMiss[poNumberCacheKey(vendor)]);
    if (!missing.length) return Promise.resolve();
    const failKey = [state.poFrom, state.poTo, poIssuedOn(), missing.join("\n")].join("|");
    if (state.poNumberFailed === failKey) return Promise.resolve();
    if (state.poNumberFlight) return state.poNumberFlight;
    const issued = poIssuedOn();
    const from = state.poFrom;
    const to = state.poTo;
    const query = new URLSearchParams();
    query.set("issued_on", issued);
    query.set("start", from);
    query.set("end", to);
    missing.forEach((vendor) => query.append("vendor", vendor));
    state.poNumberFlight = fetch(apiBase() + "/po-sheet/numbers?" + query.toString(), { headers: authHeaders(false) })
      .then(async (response) => {
        if (response.status === 401 || response.status === 403) {
          forceLogout();
          throw new Error("다시 로그인하세요.");
        }
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "발주번호를 불러오지 못했습니다.");
        rememberPoNumbers(issued, from, to, body.numbers || []);
        missing.forEach((vendor) => {
          const key = [issued, from, to, vendor].join("|");
          if (!state.poNumbers[key]) state.poNumberMiss[key] = true;
        });
      })
      .catch((err) => {
        state.poNumberFailed = failKey;
        throw err;
      })
      .finally(() => {
        state.poNumberFlight = null;
      });
    return state.poNumberFlight;
  }

  function issuePoNumbers() {
    ensurePoRange();
    const missing = poVendorsInView().filter((vendor) => !poVendorNumber(vendor));
    if (!missing.length) return Promise.resolve();
    const issued = poIssuedOn();
    const from = state.poFrom;
    const to = state.poTo;
    missing.forEach((vendor) => delete state.poNumberMiss[poNumberCacheKey(vendor)]);
    state.poNumberFailed = "";
    return fetch(apiBase() + "/po-sheet/numbers", {
      method: "POST",
      headers: authHeaders(true),
      body: JSON.stringify({ issued_on: issued, start: from, end: to, vendors: missing })
    }).then(async (response) => {
      if (response.status === 401 || response.status === 403) {
        forceLogout();
        throw new Error("다시 로그인하세요.");
      }
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(body.message || "발주번호를 만들지 못했습니다.");
      rememberPoNumbers(issued, from, to, body.numbers || []);
      if (missing.some((vendor) => !state.poNumbers[[issued, from, to, vendor].join("|")])) {
        throw new Error("발주번호를 만들지 못했습니다.");
      }
    });
  }

  function fitPoDayColumns() {
    const scroller = document.querySelector(".week-board-pane .grid-scroll");
    const table = scroller && scroller.querySelector("table.po-sheet");
    if (!scroller || !table) return;
    const sticky = 424;
    const room = scroller.clientWidth - sticky;
    if (room < 80) return;
    const dayCount = table.querySelectorAll("thead th.po-day").length;
    const count = Math.min(dayCount || 1, Math.max(1, Math.floor(room / 52)));
    const dayWidth = room / count;
    const cols = table.querySelectorAll("col");
    for (let index = 4; index < 4 + dayCount && index < cols.length; index += 1) {
      cols[index].style.width = dayWidth + "px";
    }
    table.querySelectorAll(".po-day").forEach((cell) => {
      cell.style.width = dayWidth + "px";
      cell.style.minWidth = dayWidth + "px";
      cell.style.maxWidth = dayWidth + "px";
    });
  }

  function showPoCatalogTab(tab) {
    const next = tab === "items" ? "items" : "vendors";
    if (!isPoCatalogView() || state.poCatalogTab === next) return;
    state.poCatalogTab = next;
    state.poVendorAdding = false;
    if (next === "vendors") state.poItemAdding = false;
    $("crumb").textContent = next === "items" ? "발주품목" : "발주업체";
    renderCriteria();
    renderCommand();
    paintList();
    renderStatus();
    paintTab();
  }

  function poCatalogTabs() {
    const tabs = el("div", { class: "smd-stage-tabs" });
    const vendorTab = el("button", { type: "button", class: isPoVendorView() ? "is-active" : "" }, "발주업체");
    const itemTab = el("button", { type: "button", class: isPoItemsView() ? "is-active" : "" }, "발주품목");
    vendorTab.addEventListener("click", () => showPoCatalogTab("vendors"));
    itemTab.addEventListener("click", () => showPoCatalogTab("items"));
    tabs.append(vendorTab, itemTab);
    return tabs;
  }

  function poVendorChoices() {
    const rows = [];
    const seen = {};
    (state.poVendors || []).forEach((row) => {
      const name = String(row.name || "").trim();
      if (!name || seen[name]) return;
      seen[name] = true;
      rows.push({ code: String(row.code || "").trim(), name: name });
    });
    (state.poLines || []).forEach((row) => {
      const name = String(row.vendor || "").trim();
      if (!name || seen[name]) return;
      seen[name] = true;
      const supplier = (data.vendors || []).find((vendor) => String(vendor.name || "").trim() === name);
      rows.push({ code: supplier ? String(supplier.code || "").trim() : "", name: name });
    });
    return rows;
  }

  function poVendorRows() {
    const q = String((state.filters && state.filters.q) || "").trim().toLowerCase();
    return (state.poVendors || []).filter((row) => !q || (String(row.code || "") + " " + String(row.name || "")).toLowerCase().includes(q));
  }

  function poItemRows() {
    const vendor = String(state.poItemVendor || "").trim();
    const q = String((state.filters && state.filters.q) || "").trim().toLowerCase();
    if (!vendor) return [];
    return (state.poLines || []).filter((row) => {
      if (String(row.vendor || "").trim() !== vendor) return false;
      if (!String(row.code || "").trim() && !row.isNew) return false;
      if (!q) return true;
      return (String(row.code || "") + " " + String(row.name || "")).toLowerCase().includes(q);
    });
  }

  function poHandledItems(vendor) {
    const name = String(vendor || "").trim();
    const have = {};
    (state.poLines || []).forEach((row) => {
      if (String(row.vendor || "").trim() !== name) return;
      const key = normalizeItemCode(row.code);
      if (key) have[key] = true;
    });
    const prices = (data.prices || []).filter((price) => !price.draft && String(price.vendor || "").trim() === name && price.code);
    const active = prices.filter((price) => price.status === "적용중");
    const source = active.length ? active : prices.filter((price) => price.status !== "종료");
    const seen = {};
    const rows = [];
    source.forEach((price) => {
      const key = normalizeItemCode(price.code);
      if (!key || have[key] || seen[key]) return;
      seen[key] = true;
      rows.push({ code: price.code, name: poItemName(price.code) || price.name || "" });
    });
    rows.sort((a, b) => String(a.code).localeCompare(String(b.code)));
    return rows;
  }

  function paintPoCatalog(host) {
    const wrap = el("div");
    wrap.append(poCatalogTabs());
    if (isPoVendorView()) paintPoVendorBody(wrap);
    else paintPoItemBody(wrap);
    host.replaceChildren(wrap);
    const meta = document.querySelector(".list-pane .cap-meta");
    if (!meta) return;
    if (isPoVendorView()) {
      const dirty = Object.keys(state.poVendorDirty).length + (state.poVendorDeleted || []).length;
      meta.textContent = "발주업체" + (state.poVendors ? " · " + poVendorRows().length + "곳" : "") + (dirty ? " · 미저장 " + dirty : "");
      return;
    }
    const dirty = Object.keys(state.poLineDirty).length + (state.poDeleted || []).length;
    const vendor = String(state.poItemVendor || "").trim();
    meta.textContent = "발주품목" + (vendor ? " · " + vendor : "") + (state.poLines ? " · " + poItemRows().length + "품목" : "") + (dirty ? " · 미저장 " + dirty : "");
  }

  function paintPoVendorBody(wrap) {
    if (!state.poVendors) {
      wrap.append(el("div", { class: "material-empty" }, "발주업체를 불러오는 중입니다."));
      return;
    }
    if (state.poVendorError) {
      wrap.append(el("div", { class: "material-empty" }, state.poVendorError));
      return;
    }
    if (state.poVendorAdding) wrap.append(poVendorAddBar());
    const rows = poVendorRows();
    if (!rows.length) wrap.append(el("div", { class: "material-empty" }, "표시할 업체가 없습니다. 추가로 협력사를 넣을 수 있습니다."));
    wrap.append(buildPoVendorTable(rows));
  }

  function poSupplierChoices(text) {
    const needle = String(text || "").trim().toLowerCase();
    const used = {};
    (state.poVendors || []).forEach((row) => {
      const code = String(row.code || "").trim().toUpperCase();
      const name = String(row.name || "").trim();
      if (code) used["c:" + code] = true;
      if (name) used["n:" + name] = true;
    });
    return (data.vendors || [])
      .filter((vendor) => vendor && !vendor.draft && vendor.use === "사용" && vendor.code && vendor.name)
      .filter((vendor) => !used["c:" + String(vendor.code).trim().toUpperCase()] && !used["n:" + String(vendor.name).trim()])
      .filter((vendor) => {
        if (!needle) return true;
        const blob = (vendor.code + " " + vendor.name + " " + (vendor.contact || "") + " " + vendorGroups(vendor).join(" ")).toLowerCase();
        return blob.includes(needle);
      })
      .sort((a, b) => String(a.name).localeCompare(String(b.name), "ko"))
      .slice(0, 30);
  }

  function poVendorAddBar() {
    const bar = el("div", { class: "po-vendor-add" });
    const root = el("div", { class: "lookup" });
    const input = el("input", {
      type: "search",
      "data-po-vendor-pick": "1",
      placeholder: "협력사명·코드 검색",
      autocomplete: "off"
    });
    const list = el("div", { class: "lookup-list", hidden: true });
    let active = -1;
    let matches = [];

    function closeList() {
      list.hidden = true;
      list.replaceChildren();
      active = -1;
      matches = [];
    }

    function paintChoices() {
      list.replaceChildren();
      if (!matches.length) {
        list.append(el("div", { class: "lookup-empty" }, "일치하는 협력사가 없습니다."));
        list.hidden = false;
        return;
      }
      matches.forEach((vendor, index) => {
        const option = el("button", {
          type: "button",
          class: "lookup-option" + (index === active ? " is-active" : ""),
          "data-index": String(index)
        }, vendor.code + "  " + vendor.name);
        option.addEventListener("mousedown", (event) => {
          event.preventDefault();
          pickPoVendor(vendor);
        });
        list.append(option);
      });
      list.hidden = false;
    }

    function openList(text) {
      matches = poSupplierChoices(text);
      active = matches.length ? 0 : -1;
      paintChoices();
    }

    function moveActive(step) {
      if (!matches.length) return;
      active = (active + step + matches.length) % matches.length;
      paintChoices();
      const option = list.querySelector('.lookup-option[data-index="' + active + '"]');
      if (option) option.scrollIntoView({ block: "nearest" });
    }

    input.addEventListener("focus", () => openList(input.value));
    input.addEventListener("input", () => openList(input.value));
    input.addEventListener("keydown", (event) => {
      if (event.key === "ArrowDown") {
        event.preventDefault();
        if (list.hidden) openList(input.value);
        else moveActive(1);
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        if (!list.hidden) moveActive(-1);
      } else if (event.key === "Enter" && !list.hidden && active >= 0 && matches[active]) {
        event.preventDefault();
        pickPoVendor(matches[active]);
      } else if (event.key === "Escape") {
        closeList();
      }
    });
    input.addEventListener("blur", () => setTimeout(closeList, 120));
    const cancel = el("button", { type: "button", class: "btn" }, "취소");
    cancel.addEventListener("click", () => {
      state.poVendorAdding = false;
      paintList();
    });
    root.append(input, list);
    bar.append(el("span", {}, "협력사"), root, cancel);
    return bar;
  }

  function pickPoVendor(vendor) {
    const code = String(vendor.code || "").trim().toUpperCase();
    const name = String(vendor.name || "").trim();
    if (!code || !name) return;
    const exists = (state.poVendors || []).some((row) => String(row.code || "").trim().toUpperCase() === code || String(row.name || "").trim() === name);
    if (exists) {
      toast("이미 있는 발주업체입니다.");
      return;
    }
    if (!state.poVendors) state.poVendors = [];
    const row = { id: "new-" + Date.now(), code: code, name: name, savedName: name, isNew: true };
    state.poVendors.push(row);
    state.poVendorDirty[String(row.id)] = true;
    state.poVendorSelected = String(row.id);
    state.poVendorAdding = false;
    paintList();
    renderCommand();
    renderStatus();
  }

  function buildPoVendorTable(rows) {
    const table = el("table", { class: "grid po-vendors" });
    const head = el("tr");
    ["업체코드", "업체명"].forEach((label) => head.append(el("th", {}, label)));
    table.append(el("thead", {}, head));
    const body = el("tbody");
    rows.forEach((row) => {
      const selected = String(state.poVendorSelected || "") === String(row.id);
      const tr = el("tr", { class: (selected ? "is-selected" : "") + (row.isNew ? " is-dirty" : "") });
      tr.addEventListener("click", () => {
        state.poVendorSelected = String(row.id);
        const host = tr.closest("tbody");
        if (!host) return;
        host.querySelectorAll("tr").forEach((node) => node.classList.remove("is-selected"));
        tr.classList.add("is-selected");
        renderCommand();
      });
      tr.append(el("td", {}, row.code || ""));
      tr.append(el("td", {}, row.name || ""));
      body.append(tr);
    });
    table.append(body);
    return table;
  }

  function addPoVendor() {
    if (!poSupplierChoices("").length) {
      toast(state.poVendorAdding ? "더 추가할 협력사가 없습니다." : "추가할 협력사가 없습니다.");
      state.poVendorAdding = false;
      paintList();
      return;
    }
    state.poVendorAdding = true;
    paintList();
    const input = document.querySelector("[data-po-vendor-pick]");
    if (input) input.focus();
  }

  function deletePoVendor() {
    const id = String(state.poVendorSelected || "");
    const row = (state.poVendors || []).find((item) => String(item.id) === id);
    if (!row) {
      toast("삭제할 업체를 선택하세요.");
      return;
    }
    if (!row.isNew) state.poVendorDeleted.push(Number(row.id));
    delete state.poVendorDirty[id];
    state.poVendors = state.poVendors.filter((item) => String(item.id) !== id);
    if (String(state.poItemVendor || "").trim() === String(row.savedName || row.name || "").trim()) state.poItemVendor = "";
    state.poVendorSelected = "";
    paintList();
    renderCriteria();
    renderCommand();
  }

  function applyPoVendors(body) {
    state.poVendors = (body.vendors || []).map((row) => ({
      id: row.id,
      code: row.code || "",
      name: row.name || "",
      savedName: row.name || ""
    }));
    state.poVendorDirty = {};
    state.poVendorDeleted = [];
    state.poVendorSelected = "";
    state.poVendorAdding = false;
    state.poVendorError = "";
  }

  function loadPoVendors(force) {
    if (!force && Array.isArray(state.poVendors) && !state.poVendorError) {
      if (isPoCatalogView()) {
        paintList();
        renderCommand();
      }
      return Promise.resolve(state.poVendors);
    }
    return fetch(apiBase() + "/po-sheet/vendors", { headers: authHeaders(false) })
      .then(async (response) => {
        if (response.status === 401 || response.status === 403) {
          forceLogout();
          throw new Error("다시 로그인하세요.");
        }
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "발주업체를 불러오지 못했습니다.");
        return body;
      })
      .then((body) => {
        applyPoVendors(body);
        if (isPoCatalogView()) {
          paintList();
          renderCriteria();
          renderCommand();
          renderStatus();
        }
        return state.poVendors;
      })
      .catch((err) => {
        if (!Array.isArray(state.poVendors)) state.poVendors = [];
        state.poVendorError = (err && err.message) || "발주업체를 불러오지 못했습니다.";
        if (isPoCatalogView()) paintList();
        toast(state.poVendorError);
        return Promise.reject(err);
      });
  }

  function savePoVendors() {
    const vendors = (state.poVendors || []).map((row, index) => ({
      id: row.isNew ? null : row.id,
      code: String(row.code || "").trim(),
      name: String(row.name || "").trim(),
      sort: index + 1
    }));
    if (vendors.some((row) => !row.code || !row.name)) {
      toast("협력사를 선택하세요.");
      return;
    }
    const names = {};
    const codes = {};
    for (let index = 0; index < vendors.length; index += 1) {
      const name = vendors[index].name;
      const code = vendors[index].code.toUpperCase();
      if (names[name] || codes[code]) {
        toast("같은 업체가 두 번 있습니다.");
        return;
      }
      names[name] = true;
      codes[code] = true;
    }
    const deleteIds = (state.poVendorDeleted || []).filter((id) => Number(id) > 0);
    if (!Object.keys(state.poVendorDirty).length && !deleteIds.length) {
      toast("변경된 내용이 없습니다.");
      return;
    }
    fetch(apiBase() + "/po-sheet/vendors", {
      method: "PUT",
      headers: authHeaders(true),
      body: JSON.stringify({ vendors: vendors, delete_ids: deleteIds })
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "발주업체를 저장하지 못했습니다.");
        return body;
      })
      .then((body) => {
        applyPoVendors(body);
        toast("발주업체를 저장했습니다.");
        return loadPoLines(true);
      })
      .then(() => {
        if (isPoCatalogView()) {
          paintList();
          renderCriteria();
          renderCommand();
          renderStatus();
        }
      })
      .catch((err) => toast((err && err.message) || "발주업체를 저장하지 못했습니다."));
  }

  function paintPoItemBody(wrap) {
    if (!state.poLines) {
      wrap.append(el("div", { class: "material-empty" }, "발주품목을 불러오는 중입니다."));
      return;
    }
    if (state.poError) {
      wrap.append(el("div", { class: "material-empty" }, state.poError));
      return;
    }
    const vendor = String(state.poItemVendor || "").trim();
    if (!vendor) {
      wrap.append(el("div", { class: "material-empty" }, "업체를 선택한 뒤 취급품목을 추가하세요."));
      return;
    }
    if (state.poItemAdding) {
      const choices = poHandledItems(vendor);
      const bar = el("div", { class: "po-item-add" });
      if (!choices.length) {
        bar.append(el("span", {}, "추가할 취급품목이 없습니다."));
      } else {
        const pick = el("select", { "data-po-item-pick": "1" });
        pick.append(el("option", { value: "" }, "취급품목 선택"));
        choices.forEach((item) => pick.append(el("option", { value: item.code }, item.code + " " + (item.name || ""))));
        const add = el("button", { type: "button", class: "btn primary" }, "품목 추가");
        add.addEventListener("click", confirmPoItemAdd);
        bar.append(el("span", {}, "취급품목"), pick, add);
      }
      wrap.append(bar);
    }
    const rows = poItemRows();
    if (!rows.length) wrap.append(el("div", { class: "material-empty" }, "이 업체의 발주품목이 없습니다. 추가로 넣을 수 있습니다."));
    wrap.append(buildPoItemTable(rows));
  }

  function buildPoItemTable(rows) {
    const table = el("table", { class: "grid po-lines" });
    const head = el("tr");
    ["품번", "품명"].forEach((label) => head.append(el("th", {}, label)));
    table.append(el("thead", {}, head));
    const body = el("tbody");
    rows.forEach((row) => {
      const selected = String(state.poSelected || "") === String(row.id);
      const tr = el("tr", { class: selected ? "is-selected" : null });
      tr.addEventListener("click", () => {
        state.poSelected = String(row.id);
        const host = tr.closest("tbody");
        if (!host) return;
        host.querySelectorAll("tr").forEach((node) => node.classList.remove("is-selected"));
        tr.classList.add("is-selected");
        renderCommand();
      });
      tr.append(el("td", {}, row.code || ""));
      tr.append(el("td", {}, row.name || ""));
      body.append(tr);
    });
    table.append(body);
    return table;
  }

  function applyPoLines(body) {
    state.poLines = (body.lines || []).map((line) => ({
      id: line.id,
      vendor: line.vendor || "",
      code: line.code || "",
      name: poItemName(line.code) || line.name || ""
    }));
    state.poLineDirty = {};
    state.poDeleted = [];
    state.poSelected = "";
    state.poError = "";
  }

  function loadPoLines(force) {
    if (!force && Array.isArray(state.poLines) && !state.poError) {
      if (isPoCatalogView()) {
        paintList();
        renderCommand();
      }
      return Promise.resolve(state.poLines);
    }
    return fetch(apiBase() + "/po-sheet/lines", { headers: authHeaders(false) })
      .then(async (response) => {
        if (response.status === 401 || response.status === 403) {
          forceLogout();
          throw new Error("다시 로그인하세요.");
        }
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "발주품목을 불러오지 못했습니다.");
        return body;
      })
      .then((body) => {
        applyPoLines(body);
        if (isPoCatalogView() || isPoFormView()) {
          paintList();
          renderCommand();
          renderStatus();
        }
        return state.poLines;
      })
      .catch((err) => {
        if (!Array.isArray(state.poLines)) state.poLines = [];
        state.poError = (err && err.message) || "발주품목을 불러오지 못했습니다.";
        if (isPoCatalogView() || isPoFormView()) paintList();
        toast(state.poError);
        return Promise.reject(err);
      });
  }

  function poSheetCoversRange() {
    return state.poSheet && state.poSheet.from === state.poFrom && state.poSheet.to === state.poTo;
  }

  function loadPoCells(force) {
    ensurePoRange();
    if (!force && poSheetCoversRange()) {
      if (isPoFormView()) {
        paintList();
        renderCommand();
        renderStatus();
      }
      return Promise.resolve();
    }
    const query = "start=" + encodeURIComponent(state.poFrom) + "&end=" + encodeURIComponent(state.poTo);
    return fetch(apiBase() + "/po-sheet?" + query, { headers: authHeaders(false) })
      .then(async (response) => {
        if (response.status === 401 || response.status === 403) {
          forceLogout();
          throw new Error("다시 로그인하세요.");
        }
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "발주서 수량을 불러오지 못했습니다.");
        return body;
      })
      .then((body) => {
        const cells = {};
        (body.cells || []).forEach((cell) => {
          cells[poDirtyKey(cell.code, cell.kind || "발주", cell.day)] = cell.qty;
        });
        state.poSheet = { from: body.from || state.poFrom, to: body.to || state.poTo, cells: cells };
        if (isPoFormView()) {
          paintList();
          renderCommand();
          renderStatus();
        }
      })
      .catch((err) => {
        toast((err && err.message) || "발주서 수량을 불러오지 못했습니다.");
      });
  }

  function loadPoSheet(force) {
    const linesReady = !force && Array.isArray(state.poLines) && !state.poError;
    const jobs = [];
    if (!linesReady) jobs.push(loadPoLines(true));
    jobs.push(loadPoCells(!!force || !poSheetCoversRange()));
    Promise.all(jobs).then(() => {
      if (isPoFormView()) {
        paintList();
        renderCommand();
        renderStatus();
      }
    }).catch(() => {});
  }

  function savePoLines() {
    const lines = (state.poLines || []).map((row, index) => ({
      id: row.isNew ? null : row.id,
      vendor: row.vendor || "",
      code: row.code || "",
      name: row.name || "",
      sort: index + 1
    }));
    const deleteIds = (state.poDeleted || []).filter((id) => Number(id) > 0);
    if (!Object.keys(state.poLineDirty).length && !deleteIds.length) {
      toast("변경된 내용이 없습니다.");
      return;
    }
    fetch(apiBase() + "/po-sheet/lines", {
      method: "PUT",
      headers: authHeaders(true),
      body: JSON.stringify({ lines: lines, delete_ids: deleteIds })
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "발주품목을 저장하지 못했습니다.");
        return body;
      })
      .then((body) => {
        applyPoLines(body);
        toast("발주품목을 저장했습니다. 발주서에 반영됩니다.");
        paintList();
        renderCommand();
        renderStatus();
      })
      .catch((err) => toast((err && err.message) || "발주품목을 저장하지 못했습니다."));
  }

  function savePoQuantities() {
    const cells = Object.keys(state.poDirty).map((key) => {
      const parts = key.split("|");
      return {
        code: parts[0] || "",
        kind: parts[1] || "발주",
        day: parts[2] || "",
        qty: Number(state.poDirty[key] || 0)
      };
    }).filter((cell) => cell.code && cell.day);
    if (!cells.length) {
      toast("변경된 수량이 없습니다.");
      return;
    }
    fetch(apiBase() + "/po-sheet/cells", {
      method: "PUT",
      headers: authHeaders(true),
      body: JSON.stringify({ cells: cells })
    })
      .then(async (response) => {
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "발주서 수량을 저장하지 못했습니다.");
        return body;
      })
      .then(() => {
        if (!state.poSheet) state.poSheet = { from: state.poFrom, to: state.poTo, cells: {} };
        if (!state.poSheet.cells) state.poSheet.cells = {};
        Object.keys(state.poDirty).forEach((key) => {
          const qty = Number(state.poDirty[key] || 0);
          if (!qty) delete state.poSheet.cells[key];
          else state.poSheet.cells[key] = qty;
        });
        state.poDirty = {};
        return issuePoNumbers().then(() => {
          const label = poNumberLabel();
          toast(label ? "발주서 수량을 저장했습니다. " + label : "발주서 수량을 저장했습니다.");
        }).catch((err) => {
          toast("발주서 수량은 저장했습니다. " + ((err && err.message) || "발주번호를 만들지 못했습니다."));
        });
      })
      .then(() => {
        paintList();
        renderCommand();
        renderStatus();
        paintTab();
      })
      .catch((err) => toast((err && err.message) || "발주서 수량을 저장하지 못했습니다."));
  }

  function isYangsanVendorName(vendorName) {
    const name = String(vendorName || "").trim();
    const row = data.vendors.find((vendor) => !vendor.draft && String(vendor.name || "").trim() === name);
    return !!row && supplierGroupName(row) === "양산품";
  }

  function sendPoSheet() {
    if (state.poPdfBusy) return;
    ensurePoRange();
    if (Object.keys(state.poDirty).length) {
      toast("변경된 수량을 먼저 저장한 뒤 발송하세요.");
      return;
    }
    const days = poRangeDays();
    const groups = poPdfGroups(days);
    if (!days.length || !groups.length) {
      toast("발송할 발주 내용이 없습니다.");
      return;
    }
    const vendors = groups.map((group) => group.vendor);
    const pdfGroups = groups.filter((group) => isYangsanVendorName(group.vendor));
    const pdfCount = pdfGroups.length;
    confirmNotice(vendors.length + "개 업체를 협력사 포털로 발송할까요? 양산품 업체(" + pdfCount + "곳)는 PDF 발주서로, 나머지는 발주 양식으로 보냅니다.", () => {
      state.poPdfBusy = true;
      toast("발주서 PDF를 만들어 발송하고 있습니다.");
      const issued = poIssuedOn();
      const from = state.poFrom;
      const to = state.poTo;
      const host = el("div", { class: "po-pdf-host" });
      document.body.appendChild(host);
      issuePoNumbers()
        .then(() => {
          groups.forEach((group) => {
            group.number = poVendorNumber(group.vendor);
          });
          if (groups.some((group) => !group.number)) throw new Error("발주번호를 만들지 못했습니다.");
          return loadPoPdfLibs();
        })
        .then(async () => {
          const pdfs = [];
          for (let index = 0; index < pdfGroups.length; index += 1) {
            const group = pdfGroups[index];
            host.replaceChildren(buildPoPdfPage(group, days));
            snapPoPdfSign(host.firstChild);
            const canvas = await window.html2canvas(host.firstChild, { scale: 2, backgroundColor: "#ffffff" });
            grayscaleCanvas(canvas);
            const pdf = new window.jspdf.jsPDF({ orientation: "l", unit: "mm", format: "a3" });
            addCanvasToPdf(pdf, canvas);
            const dataUri = pdf.output("datauristring");
            const b64 = dataUri.indexOf(",") >= 0 ? dataUri.split(",")[1] : dataUri;
            pdfs.push({
              vendor: group.vendor,
              filename: "구매발주서_" + group.vendor + "_" + from + "_" + to + ".pdf",
              data_base64: b64
            });
          }
          const response = await fetch(apiBase() + "/po-sheet/send", {
            method: "POST",
            headers: authHeaders(true),
            body: JSON.stringify({ issued_on: issued, start: from, end: to, vendors: vendors, pdfs: pdfs })
          });
          if (response.status === 401 || response.status === 403) {
            forceLogout();
            throw new Error("다시 로그인하세요.");
          }
          const body = await response.json().catch(() => ({}));
          if (!response.ok) throw new Error(body.message || "발주서를 발송하지 못했습니다.");
          return body;
        })
        .then((body) => {
          rememberPoNumbers(issued, from, to, body.numbers || []);
          loadSuppliers();
          paintList();
          renderCommand();
          renderStatus();
          const count = (body.sent || []).length;
          toast(count + "개 업체 구매발주서를 발송했습니다. 협력사 포털 발주서 수신에서 확인할 수 있습니다.");
        })
        .catch((err) => toast((err && err.message) || "발주서를 발송하지 못했습니다."))
        .then(() => {
          state.poPdfBusy = false;
          host.remove();
        });
    });
  }

  function listCaption() {
    if (state.module === "sales") {
      if (state.salesView === "orders") return "EDI 목록";
      if (state.salesView === "weeks") return "주차별 스케줄 (전 제품)";
      if (state.salesView === "compare") return "전주·이번주 비교 (제품별)";
      if (state.salesView === "projects") return "프로젝트";
      if (state.salesView === "revisions") return "설변관리";
      return "입고처";
    }
    if (isPoFormView()) return "협력사 구매발주서";
    if (isPoVendorView()) return "발주업체";
    if (isPoItemsView()) return "발주품목";
    if (isMaterialsView()) return "프로젝트별 소재 입출고";
    if (isPsiView()) return "프로젝트별 PSI";
    if (isSmdQualityView()) return "SMD 양품관리";
    if (state.module === "closing") return "월별 마감";
    if (supplier && state.module === "orders") return supplierViewLabel();
    return { orders: "발주(양산품) 목록", prices: "계약 단가", items: "품목", products: "제품", vendors: supplier ? "회사 정보" : "협력사", accounts: "구매 계정", smd: "SMD", closing: "마감", requisitions: "구매청구", reqbox: "구매청구문서함" }[state.module];
  }
  function detailCaption() {
    if (state.module === "sales") {
      if (state.salesView === "orders") return "EDI 정보";
      if (state.salesView === "weeks") return "주차별";
      if (state.salesView === "compare") return "비교";
      if (state.salesView === "projects") return "프로젝트 정보";
      if (state.salesView === "revisions") return "설변 정보";
      return "입고처 정보";
    }
    if (isMaterialsView()) return "소재관리";
    if (isPsiView()) return "PSI 관리";
    if (isSmdQualityView()) return "양품관리";
    if (state.module === "closing") return "마감";
    return { orders: "발주 정보", prices: "단가 정보", items: "품목 정보", products: "제품 정보", vendors: supplier ? "회사 정보" : "협력사 정보", accounts: "계정 정보", smd: "SMD", closing: "마감", requisitions: "청구서", reqbox: "청구서" }[state.module];
  }
  function lineCaption() {
    if (state.module === "products" && state.productView === "bom") return "BOM 자재";
    if (state.module === "sales" && state.salesView === "orders") {
      const order = selectedSalesOrder();
      if (order && order._lineView === "changes") return "변경 이력";
      return "EDI 스케줄";
    }
    return { orders: "품목", prices: "단가 이력", items: "계약 단가", products: "안내", sales: "안내", vendors: "계약 단가", accounts: "안내", requisitions: "청구 품목", reqbox: "청구 품목" }[state.module];
  }
  function apiBase() {
    const configured = window.SCM_CONFIG && window.SCM_CONFIG.apiBase;
    if (configured && String(configured).trim()) return String(configured).trim().replace(/\/$/, "");
    const host = location.hostname;
    if (host === "localhost" || host === "127.0.0.1") return "http://127.0.0.1:8000";
    return "";
  }

  function checkApi() {
    const base = apiBase();
    fetch(base + "/health")
      .then((response) => {
        state.api = response.ok ? "API 연결" : "API 응답 오류";
        renderStatus();
      })
      .catch(() => {
        state.api = base ? "API 연결 안 됨" : "API 주소 없음";
        renderStatus();
      });
    fetch(base + "/auth/status")
      .then(async (response) => {
        if (!response.ok) return { configured: false };
        return response.json().catch(() => ({ configured: false }));
      })
      .catch(() => ({ configured: false }))
      .then((body) => {
        if (body && body.configured) {
          startAuth();
          return;
        }
        clearAccessToken();
        state.supplierCode = "";
        state.buyerRole = "";
        state.buyerGroup = "";
        state.buyerCompany = "";
        state.buyerDept = "";
        state.buyerName = "";
        state.buyerUsername = "";
        showLogin();
        toast(supplier
          ? "인증 설정이 없습니다. 관리자에게 문의하세요."
          : "인증 설정이 없습니다. Railway에 JWT_SECRET을 넣으세요.");
      });
  }

  function finishBoot() {
    document.documentElement.classList.remove("boot");
  }

  function startAuth() {
    const token = readAccessToken();
    if (!token) {
      showLogin();
      return;
    }
    const sessionPath = supplier ? "/auth/supplier/session" : "/auth/me";
    fetch(apiBase() + sessionPath, { headers: { Authorization: "Bearer " + token } })
      .then(async (response) => {
        if (!response.ok) throw new Error("unauthorized");
        return response.json();
      })
      .then((me) => enterSession(me))
      .catch(() => forceLogout());
  }

  function forceLogout() {
    clearAccessToken();
    state.supplierCode = "";
    state.buyerRole = "";
    state.buyerGroup = "";
    state.buyerCompany = "";
    state.buyerDept = "";
    state.buyerName = "";
    state.buyerUsername = "";
    setLogoutVisible(false);
    const name = $("session-name");
    if (name) name.textContent = "";
    const role = document.querySelector(".session-key");
    if (!supplier && role) role.textContent = "구매사";
    const foot = document.querySelector(".nav-foot");
    if (!supplier && foot) foot.textContent = "구매 담당";
    const company = document.querySelector(".session strong");
    if (company) company.textContent = supplier ? "" : "(주)지에스테크";
    syncAccountsNav();
    showLogin();
  }

  function showLogin() {
    setSupplierSetup(false);
    const panel = $("login");
    if (panel) panel.hidden = false;
    setLogoutVisible(false);
    finishBoot();
    const input = document.querySelector("#login-form input[name=username]");
    if (input) input.focus();
  }

  function enterSession(me) {
    const panel = $("login");
    if (panel) panel.hidden = true;
    const name = $("session-name");
    if (name) name.textContent = me.name || me.username || "";
    setLogoutVisible(true);
    const error = $("login-error");
    if (error) error.textContent = "";
    if (supplier) {
      state.supplierCode = me.username || "";
      const company = document.querySelector(".session strong");
      if (company) company.textContent = me.name || "";
    } else {
      state.buyerRole = me.role || "buyer";
      state.buyerGroup = me.group || "구매";
      state.buyerCompany = me.reqCompany || "";
      state.buyerDept = me.reqDept || "";
      state.buyerName = me.name || me.username || "";
      state.buyerUsername = me.username || "";
      const role = document.querySelector(".session-key");
      if (role) role.textContent = me.roleLabel || buyerRoleLabel(state.buyerRole);
      const company = document.querySelector(".session strong");
      if (company) company.textContent = isReqShared() ? "전체 부서" : (state.buyerCompany || "(주)지에스테크");
      const foot = document.querySelector(".nav-foot");
      if (foot) foot.textContent = buyerRoleFoot(state.buyerRole);
      syncAccountsNav();
      if (isReqOnly() && state.module !== "requisitions") {
        openModule("requisitions");
      } else if (isSmdGroupOnly() && state.module !== "smd") {
        openModule("smd", { smdView: "quality" });
      } else if (isSalesGroupOnly() && state.module !== "sales") {
        openModule("sales", { salesView: "locations" });
      }
    }
    loadSuppliers();
    finishBoot();
  }

  function setLogoutVisible(on) {
    const button = $("logout");
    if (button) button.hidden = !on;
  }

  function logoutSession() {
    forceLogout();
  }

  function setSupplierSetup(on) {
    supplierSetup = on;
    const confirm = $("login-confirm-label");
    if (confirm) confirm.hidden = !on;
    const submit = $("login-submit");
    if (submit) submit.textContent = on ? "비밀번호 설정" : "로그인";
    const password = document.querySelector('#login-form input[name="password"]');
    if (password) {
      password.autocomplete = on ? "new-password" : "current-password";
      // 최초/초기화 직후에는 빈 비밀번호로도 설정 안내를 받을 수 있게 한다.
      password.required = !!on;
    }
    const confirmInput = document.querySelector('#login-form input[name="confirm"]');
    if (confirmInput) confirmInput.required = !!on;
  }

  function submitLogin(event) {
    event.preventDefault();
    const form = event.target;
    const username = String(new FormData(form).get("username") || "");
    const password = String(new FormData(form).get("password") || "");
    const error = $("login-error");
    if (supplier) {
      if (supplierSetup) setSupplierPassword(username, password, String(new FormData(form).get("confirm") || ""));
      else supplierLogin(username, password);
      return;
    }
    if (!String(username || "").trim()) {
      toast("아이디를 입력하세요.");
      return;
    }
    if (!String(password || "")) {
      toast("비밀번호를 입력하세요.");
      return;
    }
    fetch(apiBase() + "/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ username: username.trim(), password: password })
    })
      .then(async (response) => {
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) {
          if (error) error.textContent = "";
          toast(buyerAuthMessage(payload, "로그인하지 못했습니다."));
          return;
        }
        writeAccessToken(payload.access_token);
        enterSession(payload);
      })
      .catch(() => {
        if (error) error.textContent = "";
        toast("인증 서버에 연결하지 못했습니다.");
      });
  }

  function buyerAuthMessage(payload, fallback) {
    if (payload && payload.code === "auth_not_configured") {
      return "인증 설정이 없습니다. Railway에 JWT_SECRET을 넣으세요.";
    }
    if (payload && payload.code === "no_accounts") {
      return "구매 계정이 없습니다. AUTH_USERNAME, AUTH_PASSWORD를 한 번만 넣으세요.";
    }
    if (payload && payload.code === "unauthorized") {
      return "아이디 또는 비밀번호가 올바르지 않습니다.";
    }
    return (payload && payload.message) || fallback;
  }

  function supplierLogin(code, password) {
    const trimmed = String(code || "").trim();
    if (!trimmed) {
      toast("협력사코드를 입력하세요.");
      return;
    }
    fetch(apiBase() + "/auth/supplier/login", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ code: trimmed, password: password || "" })
    })
      .then(async (response) => {
        const payload = await response.json().catch(() => ({}));
        if (response.status === 409 && payload.code === "password_unset") {
          beginSupplierPasswordSetup();
          return;
        }
        if (!response.ok) {
          toast(supplierAuthMessage(payload, "로그인하지 못했습니다."));
          return;
        }
        writeAccessToken(payload.access_token);
        enterSession(payload);
      })
      .catch(() => toast("인증 서버에 연결하지 못했습니다."));
  }

  function beginSupplierPasswordSetup() {
    setSupplierSetup(true);
    const password = document.querySelector('#login-form input[name="password"]');
    const confirm = document.querySelector('#login-form input[name="confirm"]');
    if (password) password.value = "";
    if (confirm) confirm.value = "";
    toast("비밀번호를 설정하세요. 8자 이상으로 입력한 뒤 한 번 더 확인합니다.");
    if (password) password.focus();
  }

  function setSupplierPassword(code, password, confirm) {
    const trimmed = String(code || "").trim();
    if (!trimmed) {
      toast("협력사코드를 입력하세요.");
      return;
    }
    if (password.length < 8) {
      toast("비밀번호는 8자 이상으로 입력하세요.");
      return;
    }
    if (password !== confirm) {
      toast("비밀번호 확인이 서로 다릅니다. 같은 비밀번호를 두 칸에 입력하세요.");
      return;
    }
    fetch(apiBase() + "/auth/supplier/password", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ code: trimmed, password: password })
    })
      .then(async (response) => {
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) {
          if (payload.code === "password_already_set") {
            setSupplierSetup(false);
            toast("이미 비밀번호가 설정되어 있습니다. 설정한 비밀번호로 다시 로그인하세요.");
            return;
          }
          toast(supplierAuthMessage(payload, "비밀번호를 설정하지 못했습니다."));
          return;
        }
        setSupplierSetup(false);
        writeAccessToken(payload.access_token);
        enterSession(payload);
        toast("비밀번호를 설정했습니다.");
      })
      .catch(() => toast("인증 서버에 연결하지 못했습니다."));
  }

  function supplierAuthMessage(payload, fallback) {
    if (payload && payload.code === "supplier_not_registered") {
      return "업체등록이 되어 있지 않습니다. 구매사에 문의하세요.";
    }
    if (payload && payload.code === "supplier_stopped") {
      return "사용 중지된 협력사입니다. 구매사에 문의하세요.";
    }
    if (payload && payload.code === "auth_not_configured") {
      return "인증 설정이 없습니다. Railway에 JWT_SECRET을 넣으세요.";
    }
    if (payload && payload.code === "password_already_set") {
      return "이미 비밀번호가 설정되어 있습니다. 설정한 비밀번호로 로그인하세요.";
    }
    if (payload && payload.code === "unauthorized") {
      return payload.message || "비밀번호가 올바르지 않습니다.";
    }
    return (payload && payload.message) || fallback;
  }

  function countText(count) { return count + "건을 조회했습니다."; }
  function toast(message) {
    noticeAction = null;
    const panel = $("notice");
    const text = $("notice-text");
    const button = $("notice-ok");
    const cancel = $("notice-cancel");
    if (!panel || !text) return;
    if (cancel) cancel.hidden = true;
    if (button) {
      button.textContent = "확인";
      button.classList.remove("danger");
    }
    text.textContent = message;
    panel.hidden = false;
    if (button) button.focus();
  }
  function money(value) {
    if (value === "" || value == null || Number.isNaN(Number(value))) return "";
    return Math.round(Number(value)).toLocaleString("ko-KR");
  }
  function qty(value) {
    return Number(value || 0).toLocaleString("ko-KR", { maximumFractionDigits: 2 });
  }
  function fieldText(record, field, editable) {
    let value = record[field.key];
    if (field.key === "unit" && state.module === "prices" && (value == null || value === "")) {
      const item = data.items.find((row) => row.code === record.code);
      value = item ? item.unit : "";
    }
    if ((value == null || value === "") && field.key === "to" && !editable) return "—";
    if (field.money && !editable && value !== "" && value != null) return money(value);
    return show(value);
  }
  function show(value) { return value == null ? "" : String(value); }
  function formatDate(date) {
    return new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Seoul",
      year: "numeric",
      month: "2-digit",
      day: "2-digit"
    }).format(date);
  }
  function formatTime(date) {
    return new Intl.DateTimeFormat("en-GB", {
      timeZone: "Asia/Seoul",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false
    }).format(date);
  }
  function cssEscape(value) {
    return window.CSS && CSS.escape ? CSS.escape(value) : value.replace(/"/g, '\\"');
  }
  function el(tag, attrs) {
    const node = document.createElement(tag);
    const children = Array.prototype.slice.call(arguments, 2);
    Object.entries(attrs || {}).forEach(([key, value]) => {
      if (value == null) return;
      if (key === "class") node.className = value;
      else if (key === "onclick" || key === "onkeydown") node.addEventListener(key.slice(2), value);
      else node.setAttribute(key, value);
    });
    children.flat().forEach((child) => {
      if (child == null || child === "") return;
      node.append(child.nodeType ? child : document.createTextNode(String(child)));
    });
    return node;
  }
})();
