/* LMS-DSS prototipe: pengatur state tampilan dan helper grafik.
   ?state=empty | loading | error  mengganti isi area data dengan state yang sesuai. */
(function () {
  var p = new URLSearchParams(location.search);
  var s = p.get("state");
  if (s === "empty" || s === "loading" || s === "error" || s === "success") document.body.setAttribute("data-state", s);
})();
if (window.Chart) { Chart.defaults.font.family = getComputedStyle(document.body).fontFamily; Chart.defaults.font.size = 13; Chart.defaults.color = "#202020"; Chart.defaults.maxBarThickness = 24; }
window.LMS = {
  colors: { blue: "#0F7B57", teal: "#0F766E", grid: "#E3E9E6", ink: "#202020" },
  sempit: function () { return window.innerWidth < 600; },
  // Label panjang dipecah per baris agar tidak terpotong di layar sempit.
  baris: function (s, maks) {
    var hasil = [], kini = "";
    s.split(" ").forEach(function (k) {
      if (kini && (kini + " " + k).length > maks) { hasil.push(kini); kini = k; } else { kini = kini ? kini + " " + k : k; }
    });
    hasil.push(kini);
    return hasil.length > 1 ? hasil : s;
  },
  bar: function (id, labels, data, label, color, max) {
    if (LMS.sempit()) labels = labels.map(function (s) { return LMS.baris(s, 16); });
    var el = document.getElementById(id); if (!el || !window.Chart) return null;
    return new Chart(el, {
      type: "bar",
      data: { labels: labels, datasets: [{ label: label, data: data, backgroundColor: color || LMS.colors.blue, borderRadius: 4 }] },
      options: { responsive: true, maintainAspectRatio: false, indexAxis: "y",
        plugins: { legend: { display: false } },
        scales: { x: { min: 0, max: max || 4, grid: { color: LMS.colors.grid }, ticks: { color: LMS.colors.ink } },
                  y: { grid: { display: false }, ticks: { color: LMS.colors.ink, autoSkip: false, font: { size: LMS.sempit() ? 11 : 13 } } } } }
    });
  }
};

(function () {
  var btn = document.getElementById("toggle-drawer"); if (!btn) return;
  try { if (localStorage.getItem("lms-drawer") === "closed") { document.body.classList.add("drawer-collapsed"); btn.setAttribute("aria-expanded", "false"); } } catch (e) {}
  btn.addEventListener("click", function () {
    var c = document.body.classList.toggle("drawer-collapsed");
    btn.setAttribute("aria-expanded", c ? "false" : "true");
    try { localStorage.setItem("lms-drawer", c ? "closed" : "open"); } catch (e) {}
  });
})();
