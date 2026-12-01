/* Peraga SAW di halaman depan: rumus dan skala sama dengan engine (data lengkap). Kandidat rekaan. */
(function () {
  var form = document.getElementById("dp-geser"), wadah = document.getElementById("dp-baris");
  if (!form || !wadah) return;
  var KRITERIA = [["c1", "nilai mapel", 100], ["c2", "kompetensi", 4], ["c3", "minat", 5], ["c4", "prestasi", 5]];
  var KANDIDAT = [
    { n: "Kandidat A", c1: 92, c2: 3, c3: 5, c4: 1 },
    { n: "Kandidat B", c1: 84, c2: 4, c3: 4, c4: 2 },
    { n: "Kandidat C", c1: 78, c2: 3, c3: 5, c4: 4 },
    { n: "Kandidat D", c1: 95, c2: 4, c3: 2, c4: 0 }
  ];
  var tenang = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var id = function (x) { return document.getElementById(x); };
  var angka = function (x) { return x.toFixed(1).replace(".", ","); };

  KANDIDAT.forEach(function (k) {
    var el = document.createElement("div");
    el.className = "dp-item";
    el.innerHTML = '<span class="no"></span><div class="nm"><strong></strong><small></small></div><div class="komposisi">' +
      KRITERIA.map(function (c) { return '<i class="k-' + c[0] + '"></i>'; }).join("") + '</div><span class="sk"></span>';
    el.querySelector("strong").textContent = k.n;
    k.el = el;
    wadah.appendChild(el);
  });

  function hitung() {
    var mentah = KRITERIA.map(function (c) { return +id("b-" + c[0]).value; });
    var total = mentah.reduce(function (a, b) { return a + b; }, 0);
    var bobot = mentah.map(function (m) { return total ? m / total : 0; });
    KRITERIA.forEach(function (c, i) { id("o-" + c[0]).textContent = Math.round(bobot[i] * 100) + "%"; });
    var lama = KANDIDAT.map(function (k) { return k.el.getBoundingClientRect().top; });
    KANDIDAT.forEach(function (k) {
      k.sumbang = KRITERIA.map(function (c, i) { return 100 * bobot[i] * k[c[0]] / c[2]; });
      k.skor = k.sumbang.reduce(function (a, b) { return a + b; }, 0);
    });
    KANDIDAT.slice().sort(function (a, b) { return b.skor - a.skor || b.c1 - a.c1; }).forEach(function (k, i) {
      var m = k.sumbang.indexOf(Math.max.apply(null, k.sumbang));
      k.el.querySelector(".no").textContent = i + 1;
      k.el.querySelector(".sk").textContent = angka(k.skor);
      k.el.querySelector("small").textContent = total ? "paling terbantu " + KRITERIA[m][1] + " (" + angka(k.sumbang[m]) + ")" : "bobotnya masih nol semua";
      k.el.querySelectorAll(".komposisi i").forEach(function (b, j) { b.style.width = k.sumbang[j] + "%"; });
      k.el.classList.toggle("atas", i === 0 && total > 0);
      wadah.appendChild(k.el);
    });
    if (tenang) return;
    KANDIDAT.forEach(function (k, i) {
      var beda = lama[i] - k.el.getBoundingClientRect().top;
      if (beda && k.el.animate) k.el.animate([{ transform: "translateY(" + beda + "px)" }, { transform: "none" }], { duration: 320, easing: "cubic-bezier(.2,.7,.2,1)" });
    });
  }
  form.addEventListener("input", hitung);
  form.addEventListener("reset", function () { setTimeout(hitung, 0); });
  form.addEventListener("submit", function (e) { e.preventDefault(); });
  hitung();
})();
