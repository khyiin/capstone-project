/* MinglaRent front-end helpers.
   Progressive enhancement only - every page works without JavaScript. */
(function () {
  "use strict";

  var COMPARE_KEY = "minglarent:compare";

  /* --- Icons ------------------------------------------------------------- */
  function renderIcons() {
    if (window.lucide && typeof window.lucide.createIcons === "function") {
      window.lucide.createIcons();
    }
  }

  /* --- Flash messages ---------------------------------------------------- */
  function initFlash() {
    document.querySelectorAll("[data-flash]").forEach(function (el) {
      var close = el.querySelector("[data-flash-close]");
      if (close) {
        close.addEventListener("click", function () { el.remove(); });
      }
      window.setTimeout(function () {
        el.style.transition = "opacity .3s ease";
        el.style.opacity = "0";
        window.setTimeout(function () { el.remove(); }, 320);
      }, 6500);
    });
  }

  /* --- Collapsible navigation (public header on small screens) ----------- */
  function initSidebar() {
    var toggle = document.querySelector("[data-sidebar-toggle]");
    var nav = document.querySelector(".site-nav");
    if (!toggle || !nav) return;
    toggle.addEventListener("click", function () { nav.classList.toggle("open"); });
    document.addEventListener("click", function (e) {
      if (window.innerWidth > 720) return;
      if (!nav.classList.contains("open")) return;
      if (nav.contains(e.target) || toggle.contains(e.target)) return;
      nav.classList.remove("open");
    });
  }

  /* --- Public nav: highlight the option that was clicked ----------------- */
  function initSiteNav() {
    var nav = document.querySelector(".site-nav");
    if (!nav) return;
    var links = nav.querySelectorAll("a[data-nav]");
    if (!links.length) return;
    links.forEach(function (link) {
      link.addEventListener("click", function () {
        links.forEach(function (l) { l.classList.remove("active"); });
        link.classList.add("active");
        // Close the mobile nav after selecting a section
        nav.classList.remove("open");
      });
    });
  }

  /* --- Horizontal card rails: prev / next arrow buttons ------------------ */
  /* Works for every rail (discover, browse and the owner listings). The
     scrollbar itself is hidden in CSS so the arrows are the only control. */
  function initRailNav() {
    var wraps = document.querySelectorAll("[data-rail-wrap], .discover-rail-wrap, .browse-rail-wrap");
    wraps.forEach(function (wrap) {
      var rail = wrap.querySelector("[data-rail], .discover-rail, .browse-rail");
      if (!rail) return;
      var prev = wrap.querySelector("[data-rail-prev]");
      var next = wrap.querySelector("[data-rail-next]");
      var step = function () {
        var card = rail.querySelector(".browse-rail-card, .discover-card, .property-card");
        var width = card ? card.getBoundingClientRect().width : rail.clientWidth * 0.8;
        return (width || rail.clientWidth * 0.8) + 16;
      };
      if (prev) prev.addEventListener("click", function () {
        rail.scrollBy({ left: -step(), behavior: "smooth" });
      });
      if (next) next.addEventListener("click", function () {
        rail.scrollBy({ left: step(), behavior: "smooth" });
      });
    });
  }

  /* --- Dropdowns --------------------------------------------------------- */
  function initDropdowns() {
    document.querySelectorAll("[data-dropdown]").forEach(function (wrap) {
      var trigger = wrap.querySelector("[data-dropdown-toggle]");
      if (!trigger) return;
      trigger.addEventListener("click", function (e) {
        e.preventDefault();
        e.stopPropagation();
        document.querySelectorAll(".dropdown.open").forEach(function (d) {
          if (d !== wrap) d.classList.remove("open");
        });
        wrap.classList.toggle("open");
      });
    });
    document.addEventListener("click", function () {
      document.querySelectorAll(".dropdown.open").forEach(function (d) { d.classList.remove("open"); });
    });
  }

  /* --- Modals ------------------------------------------------------------ */
  function initModals() {
    document.querySelectorAll("[data-modal-open]").forEach(function (btn) {
      btn.addEventListener("click", function (e) {
        e.preventDefault();
        var target = document.getElementById(btn.getAttribute("data-modal-open"));
        if (target) target.classList.add("open");
      });
    });
    document.querySelectorAll(".modal-backdrop").forEach(function (backdrop) {
      backdrop.addEventListener("click", function (e) {
        if (e.target === backdrop) backdrop.classList.remove("open");
      });
      backdrop.querySelectorAll("[data-modal-close]").forEach(function (btn) {
        btn.addEventListener("click", function () { backdrop.classList.remove("open"); });
      });
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") {
        document.querySelectorAll(".modal-backdrop.open").forEach(function (b) { b.classList.remove("open"); });
      }
    });
  }

  /* --- Confirm forms ----------------------------------------------------- */
  function initConfirms() {
    document.querySelectorAll("form[data-confirm]").forEach(function (form) {
      form.addEventListener("submit", function (e) {
        if (!window.confirm(form.getAttribute("data-confirm"))) e.preventDefault();
      });
    });
    document.querySelectorAll("[data-confirm-click]").forEach(function (el) {
      el.addEventListener("click", function (e) {
        if (!window.confirm(el.getAttribute("data-confirm-click"))) e.preventDefault();
      });
    });
  }

  /* --- Comparison tray --------------------------------------------------- */
  function readCompare() {
    try {
      var raw = window.localStorage.getItem(COMPARE_KEY);
      var list = raw ? JSON.parse(raw) : [];
      return Array.isArray(list) ? list : [];
    } catch (err) {
      return [];
    }
  }
  function writeCompare(list) {
    try { window.localStorage.setItem(COMPARE_KEY, JSON.stringify(list.slice(0, 3))); } catch (err) { /* ignore */ }
  }
  function renderCompareTray() {
    var tray = document.querySelector("[data-compare-tray]");
    if (!tray) return;
    var list = readCompare();
    var items = tray.querySelector("[data-tray-items]");
    var count = tray.querySelector("[data-tray-count]");
    if (count) count.textContent = list.length;
    if (items) {
      items.innerHTML = "";
      list.forEach(function (item) {
        var chip = document.createElement("span");
        chip.className = "tray-chip";
        chip.textContent = item.name || ("Property #" + item.id);
        var rm = document.createElement("button");
        rm.type = "button";
        rm.className = "btn-ghost";
        rm.style.color = "#fff";
        rm.style.padding = "0";
        rm.setAttribute("aria-label", "Remove from comparison");
        rm.innerHTML = '<i data-lucide="x" class="icon icon-sm"></i>';
        rm.addEventListener("click", function () {
          writeCompare(readCompare().filter(function (x) { return String(x.id) !== String(item.id); }));
          renderCompareTray();
          syncCompareInputs();
        });
        chip.appendChild(rm);
        items.appendChild(chip);
      });
    }
    tray.classList.toggle("open", list.length > 0);
    var go = tray.querySelector("[data-tray-go]");
    if (go) {
      if (list.length < 2) {
        go.classList.add("disabled");
        go.setAttribute("aria-disabled", "true");
      } else {
        go.classList.remove("disabled");
        go.removeAttribute("aria-disabled");
      }
      go.setAttribute("href", (go.getAttribute("data-compare-url") || "/seeker/compare") +
        "?ids=" + list.map(function (x) { return x.id; }).join(","));
    }
    renderIcons();
  }
  function syncCompareInputs() {
    var list = readCompare();
    document.querySelectorAll("[data-compare-check]").forEach(function (input) {
      var id = String(input.getAttribute("data-compare-check"));
      var on = list.some(function (x) { return String(x.id) === id; });
      input.checked = on;
      var label = input.closest(".compare-toggle");
      if (label) {
        label.querySelector("[data-compare-label]") &&
          (label.querySelector("[data-compare-label]").textContent = on ? "In comparison" : "Compare");
      }
    });
  }
  function initCompare() {
    document.querySelectorAll("[data-compare-check]").forEach(function (input) {
      input.addEventListener("change", function () {
        var id = String(input.getAttribute("data-compare-check"));
        var name = input.getAttribute("data-compare-name") || "";
        var list = readCompare();
        if (input.checked) {
          if (list.length >= 3 && !list.some(function (x) { return String(x.id) === id; })) {
            window.alert("You can compare up to 3 properties at a time.");
            input.checked = false;
            return;
          }
          if (!list.some(function (x) { return String(x.id) === id; })) list.push({ id: id, name: name });
        } else {
          list = list.filter(function (x) { return String(x.id) !== id; });
        }
        writeCompare(list);
        renderCompareTray();
      });
    });
    var tray = document.querySelector("[data-compare-tray]");
    if (tray) {
      var clear = tray.querySelector("[data-tray-clear]");
      if (clear) clear.addEventListener("click", function () { writeCompare([]); renderCompareTray(); syncCompareInputs(); });
    }
    renderCompareTray();
    syncCompareInputs();
  }

  /* --- Range output ------------------------------------------------------ */
  function initRanges() {
    document.querySelectorAll("input[type='range'][data-range-output]").forEach(function (input) {
      var out = document.getElementById(input.getAttribute("data-range-output"));
      var step = function () {
        if (out) out.textContent = "PHP " + Number(input.value).toLocaleString();
      };
      input.addEventListener("input", step);
      step();
    });
  }

  /* --- Star rating input ------------------------------------------------- */
  function initStars() {
    document.querySelectorAll("[data-stars]").forEach(function (wrap) {
      var hidden = wrap.querySelector("input[type='hidden']");
      var buttons = Array.prototype.slice.call(wrap.querySelectorAll("button"));
      function paint(value) {
        buttons.forEach(function (b, i) { b.classList.toggle("on", i < value); });
      }
      if (hidden) paint(Number(hidden.value) || 0);
      buttons.forEach(function (btn, index) {
        btn.addEventListener("click", function () {
          if (hidden) hidden.value = index + 1;
          paint(index + 1);
        });
      });
    });
  }

  /* --- Auto-submit filters ---------------------------------------------- */
  function initAutoSubmit() {
    document.querySelectorAll("[data-autosubmit]").forEach(function (el) {
      el.addEventListener("change", function () {
        if (el.form) el.form.submit();
      });
    });
  }

  /* --- Collapsible advanced filter panel --------------------------------- */
  function initFilterToggle() {
    document.querySelectorAll("[data-filter-toggle]").forEach(function (btn) {
      var form = btn.closest("form");
      var panel = form ? form.querySelector("[data-filter-panel]") : null;
      if (!panel) return;
      var sync = function () {
        btn.setAttribute("aria-expanded", panel.hidden ? "false" : "true");
      };
      btn.addEventListener("click", function () {
        panel.hidden = !panel.hidden;
        sync();
      });
      sync();
    });
  }

  /* --- Tabs (client-side panels) ---------------------------------------- */
  function initTabs() {
    document.querySelectorAll("[data-tabs]").forEach(function (group) {
      var tabs = group.querySelectorAll("[data-tab]");
      var panels = group.querySelectorAll("[data-tab-panel]");
      tabs.forEach(function (tab) {
        tab.addEventListener("click", function (e) {
          e.preventDefault();
          var key = tab.getAttribute("data-tab");
          tabs.forEach(function (t) { t.classList.toggle("active", t === tab); });
          panels.forEach(function (p) { p.classList.toggle("hidden", p.getAttribute("data-tab-panel") !== key); });
        });
      });
    });
  }

  /* --- Google Maps ------------------------------------------------------- */
  function initMaps() {
    if (!window.minglaMap || !window.google || !window.google.maps) return;
    var el = document.getElementById(window.minglaMap.elementId);
    if (!el) return;
    var cfg = window.minglaMap;
    var center = { lat: cfg.center[0], lng: cfg.center[1] };
    var map = new window.google.maps.Map(el, { center: center, zoom: cfg.zoom || 14, mapTypeControl: false, streetViewControl: false });
    if (cfg.marker) {
      new window.google.maps.Marker({ position: { lat: cfg.marker[0], lng: cfg.marker[1] }, map: map, title: cfg.markerTitle || "" });
    }
    (cfg.markers || []).forEach(function (m) {
      new window.google.maps.Marker({ position: { lat: m.lat, lng: m.lng }, map: map, title: m.title || "" });
    });
  }

  /* --- Leaflet (OpenStreetMap) map helpers ------------------------------- */
  var OSM_TILES = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
  var OSM_ATTR = "&copy; OpenStreetMap contributors";

  function makeLeafletMap(el, center, zoom) {
    var map = window.L.map(el).setView(center, zoom);
    window.L.tileLayer(OSM_TILES, { maxZoom: 19, attribution: OSM_ATTR }).addTo(map);
    return map;
  }

  /* Click-to-pin location picker used when an owner adds a listing. */
  function initLocationPicker() {
    var el = document.querySelector("[data-location-picker]");
    if (!el || !window.L) return;
    var latField = document.getElementsByName(el.getAttribute("data-lat-field"))[0];
    var lngField = document.getElementsByName(el.getAttribute("data-lng-field"))[0];
    var center = (el.getAttribute("data-center") || "10.2458,123.7960").split(",").map(Number);
    var lat = parseFloat(el.getAttribute("data-lat"));
    var lng = parseFloat(el.getAttribute("data-lng"));
    var hasPin = !isNaN(lat) && !isNaN(lng);
    var map = makeLeafletMap(el, hasPin ? [lat, lng] : center, hasPin ? 16 : 13);
    var marker = null;
    var readout = document.getElementById("prop-picker-readout");

    function write(point) {
      if (latField) latField.value = point.lat.toFixed(7);
      if (lngField) lngField.value = point.lng.toFixed(7);
      if (readout) readout.textContent = point.lat.toFixed(5) + ", " + point.lng.toFixed(5);
    }
    function setPin(point) {
      if (marker) {
        marker.setLatLng(point);
      } else {
        marker = window.L.marker(point, { draggable: true }).addTo(map);
        marker.on("dragend", function (e) { write(e.target.getLatLng()); });
      }
      write(point);
    }
    map.on("click", function (e) { setPin(e.latlng); });
    if (hasPin) setPin({ lat: lat, lng: lng });
    // Leaflet needs a nudge once its container is fully laid out.
    window.setTimeout(function () { map.invalidateSize(); }, 200);
  }

  /* Read-only map that shows where a listing is. */
  function initLocationMap() {
    var el = document.querySelector("[data-location-map]");
    if (!el || !window.L) return;
    var lat = parseFloat(el.getAttribute("data-lat"));
    var lng = parseFloat(el.getAttribute("data-lng"));
    if (isNaN(lat) || isNaN(lng)) return;
    var map = makeLeafletMap(el, [lat, lng], parseInt(el.getAttribute("data-zoom"), 10) || 16);
    window.L.marker([lat, lng]).addTo(map);
    window.setTimeout(function () { map.invalidateSize(); }, 200);
  }

  /* Keep each pair of opposite property rules mutually exclusive. */
  function initPolicyPairs() {
    var pairs = window.MINGLA_POLICY_PAIRS || [];
    pairs.forEach(function (pair) {
      var first = document.querySelector("[data-policy-flag='" + pair[0] + "']");
      var second = document.querySelector("[data-policy-flag='" + pair[1] + "']");
      if (!first || !second) return;
      first.addEventListener("change", function () {
        if (first.checked) second.checked = false;
      });
      second.addEventListener("change", function () {
        if (second.checked) first.checked = false;
      });
    });
  }

  function boot() {
    renderIcons();
    initFlash();
    initSidebar();
    initSiteNav();
    initRailNav();
    initDropdowns();
    initModals();
    initConfirms();
    initCompare();
    initRanges();
    initStars();
    initAutoSubmit();
    initFilterToggle();
    initTabs();
    initMaps();
    initLocationPicker();
    initLocationMap();
    initPolicyPairs();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }

  window.MinglaRent = { renderIcons: renderIcons, readCompare: readCompare };
})();
