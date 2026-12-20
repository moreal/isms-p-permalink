(function () {
  var body = document.body;
  var version = body.dataset.version;

  // 버전 바꾸기: 지금 보던 #항목을 그대로 가지고 갑니다.
  var sel = document.getElementById("version-select");
  if (sel) sel.addEventListener("change", function () {
    location.href = "../" + sel.value + "/" + location.hash;
  });

  // 링크 복사: 항상 날짜가 들어간 고정 주소를 복사합니다.
  function permalink(id) {
    var base = new URL("../" + version + "/", location.href);
    return base.href + "#" + id;
  }
  document.addEventListener("click", function (e) {
    var b = e.target.closest("button.copy");
    if (!b) return;
    var url = permalink(b.dataset.id);
    var done = function () { var t = b.textContent; b.textContent = "복사됨"; setTimeout(function () { b.textContent = t; }, 1200); };
    if (navigator.clipboard) navigator.clipboard.writeText(url).then(done, function () { prompt("링크", url); });
    else prompt("링크", url);
  });

  // 이 버전에 없는 #항목으로 들어오면 다른 버전을 안내합니다.
  function checkHash() {
    var box = document.getElementById("missing");
    var id = decodeURIComponent(location.hash.slice(1));
    if (!id || document.getElementById(id)) { box.hidden = true; return; }
    fetch("../versions.json").then(function (r) { return r.json(); }).then(function (vj) {
      var has = vj.versions.filter(function (v) { return v.items.indexOf(id) >= 0; }).map(function (v) { return v.version; });
      box.innerHTML = "";
      var p = document.createElement("p");
      p.textContent = "#" + id + " 항목은 " + version + " 버전에 없습니다.";
      box.appendChild(p);
      if (has.length) {
        var q = document.createElement("p");
        q.append("이 항목이 있는 버전: ");
        has.forEach(function (v, i) {
          var a = document.createElement("a");
          a.href = "../" + v + "/#" + id; a.textContent = v;
          if (i) q.append(", ");
          q.appendChild(a);
        });
        box.appendChild(q);
      }
      box.hidden = false;
    }).catch(function () {});
  }
  window.addEventListener("hashchange", checkHash);
  checkHash();

  // 찾기
  var f = document.getElementById("filter");
  if (f) f.addEventListener("input", function () {
    var q = f.value.trim().toLowerCase();
    document.querySelectorAll("article.item").forEach(function (el) {
      el.classList.toggle("hidden-by-filter", q !== "" && el.textContent.toLowerCase().indexOf(q) < 0);
    });
  });
})();
