// 清單的分頁：成果與已沉澱的對話共用（E61、E64）。第一頁換掉整個清單，下一頁接在後面；
// 底部進到畫面附近時自動載入下一頁；載入下一頁失敗時停掉自動載入，改由「載入更多」重試，免得一直重送。
// 換條件時用序號丟掉舊條件還在路上的回應。
export function createPager({ end, more, fetchPage, onStart, onPage, onError }) {
  let seq = 0;
  let next = null;
  let loadingMore = false;
  const observer = new IntersectionObserver(
    (entries) => {
      if (entries.some((entry) => entry.isIntersecting)) load(true);
    },
    { rootMargin: "240px" },
  );

  // 重新觀察會立刻回報一次目前的狀態：清單很短、底部仍在畫面內時，會接著載入下一頁。
  function watch() {
    observer.unobserve(end);
    if (next !== null) observer.observe(end);
  }

  async function load(append = false) {
    if (append && (next === null || loadingMore)) return;
    if (!append) {
      // 換條件時先停掉自動載入：舊清單的下一頁位置不能用在新條件上，等新的第一頁回來再接著看底部。
      // 舊條件還在路上的下一頁會因為序號不同被丟掉，不能讓它擋住新條件的載入。
      observer.unobserve(end);
      next = null;
      loadingMore = false;
    }
    const current = append ? seq : ++seq;
    const offset = append ? next : 0;
    more.hidden = true;
    if (append) loadingMore = true;
    else onStart();
    try {
      const result = await fetchPage(offset);
      if (current !== seq) return;
      next = result.next_offset ?? null;
      onPage(result, append);
    } catch (error) {
      if (current !== seq) return;
      if (append) {
        observer.unobserve(end);
        more.hidden = false;
        return;
      }
      next = null;
      onError(error);
    } finally {
      // 舊條件的下一頁晚回來時，不能清掉新條件正在載入的標記，否則同一頁會被要兩次。
      if (append && current === seq) loadingMore = false;
    }
    if (current === seq) watch();
  }

  more.addEventListener("click", () => load(true));
  return { load };
}
