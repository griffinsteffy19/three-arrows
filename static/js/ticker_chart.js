// Monthly price with SMA, MACD histogram and stochastic: three stacked panels sharing one time axis and crosshair.
(function () {
  "use strict";
  var box = document.getElementById("chart");
  if (!box) return;
  var scheme = window.matchMedia("(prefers-color-scheme: dark)");
  var chart = echarts.init(box);
  var data = null;
  var MAX_DETAIL_MONTHS = 310; // beyond 25 years the oscillators and signal markers are only noise

  function cssVar(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  function draw() {
    if (!data) return;
    var text = cssVar("--text"), muted = cssVar("--muted"), border = cssVar("--border"), divider = cssVar("--divider");
    var one = cssVar("--series-1"), two = cssVar("--series-2"), surface = cssVar("--surface");
    var panels = [
      { top: 40, height: 240, names: ["Close", "10-month SMA"], keys: ["close", "sma"], lines: [] },
      { top: 335, height: 90, names: ["MACD histogram"], keys: ["macd_hist"], lines: [0], bars: true },
      { top: 480, height: 80, names: ["Slow stochastic"], keys: ["stoch_k"], lines: [20, 80] },
    ];
    var detailed = data.date.length <= MAX_DETAIL_MONTHS;
    if (!detailed) panels = panels.slice(0, 1);
    box.style.height = detailed ? "600px" : "330px";
    chart.resize();
    var series = [];
    panels.forEach(function (panel, index) {
      panel.names.forEach(function (name, which) {
        var line = {
          name: name, type: panel.bars ? "bar" : "line", xAxisIndex: index, yAxisIndex: index, data: data[panel.keys[which]],
          showSymbol: false, lineStyle: { width: which ? 1.5 : 2 }, itemStyle: { color: which ? two : one },
          emphasis: { disabled: true },
        };
        if (!which && panel.lines.length) {
          line.markLine = {
            silent: true, symbol: "none", label: { show: false },
            lineStyle: { color: muted, type: "solid", width: 1, opacity: 0.6 },
            data: panel.lines.map(function (y) { return { yAxis: y }; }),
          };
        }
        if (!which && index === 0 && detailed) {
          line.markPoint = {
            symbol: "triangle", symbolSize: 11,
            label: { show: false },
            data: data.changes.map(function (change) {
              var buy = change.signal === "BUY";
              return {
                coord: [change.month, change.close], symbolRotate: buy ? 0 : 180, symbolOffset: [0, buy ? 12 : -12],
                itemStyle: { color: cssVar(buy ? "--green" : "--red"), borderColor: surface, borderWidth: 1 },
              };
            }),
          };
        }
        series.push(line);
      });
    });
    var changed = {};
    data.changes.forEach(function (change) { changed[change.month] = change.signal + " on " + change.date; });

    chart.setOption({
      animation: false,
      textStyle: { color: text },
      legend: panels.map(function (panel) {
        return { data: panel.names, top: panel.top - 32, left: 8, icon: "roundRect", itemHeight: 3, itemWidth: 16, textStyle: { color: text } };
      }),
      grid: panels.map(function (panel) { return { top: panel.top, height: panel.height, left: 52, right: 16 }; }),
      axisPointer: { link: [{ xAxisIndex: "all" }] },
      tooltip: {
        trigger: "axis", confine: true, backgroundColor: surface, borderColor: border, textStyle: { color: text, fontSize: 12 },
        formatter: function (points) {
          var at = points[0].dataIndex, day = data.date[at];
          var rows = panels.map(function (panel) {
            return panel.names.map(function (name, which) {
              var value = data[panel.keys[which]][at];
              return name + ": <b>" + (value === null ? "–" : value.toFixed(2)) + "</b>";
            }).join("<br>");
          });
          return "<b>" + day + "</b>" + (changed[day] ? " · turned " + changed[day] : "") + "<br>" + rows.join("<br>");
        },
      },
      xAxis: panels.map(function (_, index) {
        return {
          type: "category", gridIndex: index, data: data.date, boundaryGap: false,
          axisLabel: { show: index === panels.length - 1, color: muted, hideOverlap: true, formatter: function (day) { return day.slice(0, 7); } }, axisTick: { show: false },
          axisLine: { onZero: false, lineStyle: { color: border } },
        };
      }),
      yAxis: panels.map(function (_, index) {
        return {
          gridIndex: index, type: detailed || index ? "value" : "log", scale: index !== 2, min: index === 2 ? 0 : null, max: index === 2 ? 100 : null,
          splitNumber: index ? 2 : 5, interval: index === 2 ? 20 : null,
          axisLabel: { color: muted, formatter: function (value) { return index === 2 && (value === 40 || value === 60) ? "" : Number(value).toLocaleString(); } }, splitLine: { show: index !== 2, lineStyle: { color: divider } },
        };
      }),
      series: series,
    }, true);
  }

  function load(range) {
    fetch(box.dataset.url + "?range=" + range)
      .then(function (response) {
        if (!response.ok) throw new Error(response.status);
        return response.json();
      })
      .then(function (body) { data = body; draw(); })
      .catch(function () { chart.clear(); chart.setOption({ title: { text: "The chart couldn't be loaded.", left: "center", top: "middle", textStyle: { color: cssVar("--muted"), fontSize: 14 } } }); });
  }

  var buttons = document.querySelectorAll("[data-range]");
  buttons.forEach(function (button) {
    button.addEventListener("click", function () {
      buttons.forEach(function (other) { other.setAttribute("aria-pressed", String(other === button)); });
      load(button.dataset.range);
    });
  });
  window.addEventListener("resize", function () { chart.resize(); });
  scheme.addEventListener("change", draw);
  load(document.querySelector('[data-range][aria-pressed="true"]').dataset.range);
}());
