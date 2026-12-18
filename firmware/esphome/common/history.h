// On-panel history for the Data page: 24 h of 10-minute slots and 14 days of daily totals.
//
// hist::work is the live copy (updated every minute). It is saved to flash (ESPHome preferences) only
// when a 10-minute slot closes, so flash sees about 144 writes a day instead of 1440. Charts are LVGL lv_chart objects (LV_USE_CHART=1 via build_flags),
// created once in code inside containers defined in ui.yaml.
#pragma once
#include <cmath>
#include <cstdint>
#include <cstdio>
#include "lvgl.h"
#include "esphome/core/preferences.h"

namespace hist {

constexpr int SLOTS = 144;  // 24 h
constexpr int SLOT_S = 600;
constexpr int DAYS = 14;
constexpr int NROOM = 8;
constexpr int16_t NONE = INT16_MIN;
constexpr uint32_t MAGIC = 0x48495332;  // "HIS2": bump if Store changes

// Temperatures in 0.1 °F.
struct Store {
  uint32_t magic;
  int32_t slot;  // newest slot, UTC epoch / SLOT_S
  int32_t day;   // newest day, local days since 1970-01-01
  int16_t ctrl[SLOTS], out[SLOTS], lo[SLOTS], hi[SLOTS];
  int16_t room[NROOM][SLOTS];
  uint8_t heat[SLOTS], cool[SLOTS];                           // minutes in the slot
  uint16_t day_heat[DAYS], day_cool[DAYS], day_blower[DAYS];  // minutes in the day
  int16_t day_out[DAYS];                                      // mean outdoor temperature
};

inline Store work{};
inline esphome::ESPPreferenceObject pref;

inline void load() {
  pref = esphome::global_preferences->make_preference<Store>(MAGIC);
  Store tmp{};
  if (pref.load(&tmp) && tmp.magic == MAGIC) work = tmp;
}
inline void save() { pref.save(&work); }
inline int32_t out_sum = 0, out_n = 0;  // today's outdoor mean, since boot

inline int32_t days_from_civil(int y, unsigned m, unsigned d) {  // Howard Hinnant's algorithm
  y -= m <= 2;
  const int era = (y >= 0 ? y : y - 399) / 400;
  const unsigned yoe = (unsigned) (y - era * 400);
  const unsigned doy = (153 * (m > 2 ? m - 3 : m + 9) + 2) / 5 + d - 1;
  const unsigned doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
  return era * 146097 + (int32_t) doe - 719468;
}

inline int16_t enc(float f) { return std::isnan(f) ? NONE : (int16_t) lroundf(f * 10.0f); }

inline void clear_slot(Store &s, int i) {
  s.ctrl[i] = s.out[i] = s.lo[i] = s.hi[i] = NONE;
  for (auto &r : s.room) r[i] = NONE;
  s.heat[i] = s.cool[i] = 0;
}
inline void clear_day(Store &s, int i) {
  s.day_heat[i] = s.day_cool[i] = s.day_blower[i] = 0;
  s.day_out[i] = NONE;
}
inline void reset(Store &s, int32_t slot, int32_t day) {
  s.magic = MAGIC;
  s.slot = slot;
  s.day = day;
  for (int i = 0; i < SLOTS; i++) clear_slot(s, i);
  for (int i = 0; i < DAYS; i++) clear_day(s, i);
}

// One sample per minute. Returns true when a new slot started (time to persist).
inline bool tick(Store &s, uint32_t epoch, int32_t day, float ctrl, float out, float lo, float hi,
                 const float rooms[NROOM], bool heating, bool cooling, bool blower) {
  const int32_t slot = (int32_t) (epoch / SLOT_S);
  if (s.magic != MAGIC) reset(s, slot, day);
  bool new_slot = false;
  if (slot != s.slot) {
    const int32_t gap = slot - s.slot;
    if (gap < 0 || gap >= SLOTS) {
      for (int i = 0; i < SLOTS; i++) clear_slot(s, i);
    } else {
      for (int32_t k = 1; k <= gap; k++) clear_slot(s, (s.slot + k) % SLOTS);
    }
    s.slot = slot;
    new_slot = true;
  }
  if (day != s.day) {
    const int32_t gap = day - s.day;
    if (gap < 0 || gap >= DAYS) {
      for (int i = 0; i < DAYS; i++) clear_day(s, i);
    } else {
      for (int32_t k = 1; k <= gap; k++) clear_day(s, (s.day + k) % DAYS);
    }
    s.day = day;
    out_sum = out_n = 0;
  }
  const int i = slot % SLOTS, d = day % DAYS;
  s.ctrl[i] = enc(ctrl);
  s.out[i] = enc(out);
  s.lo[i] = enc(lo);
  s.hi[i] = enc(hi);
  for (int r = 0; r < NROOM; r++) s.room[r][i] = enc(rooms[r]);
  if (heating && s.heat[i] < 10) s.heat[i]++;
  if (cooling && s.cool[i] < 10) s.cool[i]++;
  if (heating) s.day_heat[d]++;
  if (cooling) s.day_cool[d]++;
  if (blower) s.day_blower[d]++;
  if (!std::isnan(out)) {
    out_sum += enc(out);
    out_n++;
    s.day_out[d] = (int16_t) (out_sum / out_n);
  }
  return new_slot;
}

// ------------------------------------------------------------------------------------------- charts
static const uint32_t ROOM_COLORS[NROOM] = {0xE8ECF0, 0x8A949E, 0xFFB020, 0x4CD07D, 0x3EA6FF, 0xE86FD0, 0xFF7A2F, 0xA98BFF};
static const uint32_t C_HEAT = 0xFF7A2F, C_COOL = 0x3EA6FF, C_OUT = 0x6B7480, C_CTRL = 0xE8ECF0, C_GRID = 0x232A33,
                      C_MUTED = 0x8A949E;

struct Charts {
  lv_obj_t *temps = nullptr, *act = nullptr, *rooms = nullptr, *usage = nullptr;
  lv_chart_series_t *s_lo, *s_hi, *s_out, *s_ctrl, *s_heat, *s_cool, *s_room[NROOM], *u_heat, *u_cool;
  lv_obj_t *t_ax[3], *o_ax[3], *r_ax[3], *u_ax[3], *u_day[DAYS];
};
inline Charts ch;

inline lv_obj_t *small_label(lv_obj_t *parent, const char *text, uint32_t color = C_MUTED) {
  lv_obj_t *l = lv_label_create(parent);
  lv_obj_set_style_text_font(l, &lv_font_montserrat_14, 0);
  lv_obj_set_style_text_color(l, lv_color_hex(color), 0);
  lv_label_set_text(l, text);
  return l;
}

inline lv_obj_t *make_chart(lv_obj_t *parent, lv_chart_type_t type, int x, int y, int w, int h, int points,
                            int hdiv) {
  lv_obj_t *c = lv_chart_create(parent);
  lv_obj_set_pos(c, x, y);
  lv_obj_set_size(c, w, h);
  lv_chart_set_type(c, type);
  lv_chart_set_point_count(c, points);
  lv_chart_set_div_line_count(c, hdiv, 0);
  lv_obj_set_style_bg_opa(c, LV_OPA_TRANSP, 0);
  lv_obj_set_style_border_width(c, 0, 0);
  lv_obj_set_style_radius(c, 0, 0);
  lv_obj_set_style_pad_all(c, 0, 0);
  lv_obj_set_style_line_color(c, lv_color_hex(C_GRID), LV_PART_MAIN);
  lv_obj_set_style_line_width(c, 1, LV_PART_MAIN);
  lv_obj_set_style_line_width(c, 2, LV_PART_ITEMS);
  lv_obj_set_style_width(c, 0, LV_PART_INDICATOR);  // no point markers
  lv_obj_set_style_height(c, 0, LV_PART_INDICATOR);
  lv_obj_remove_flag(c, LV_OBJ_FLAG_CLICKABLE);
  lv_obj_remove_flag(c, LV_OBJ_FLAG_SCROLLABLE);
  return c;
}

// Three axis labels (top, middle, bottom) to the left of a chart.
inline void make_axis(lv_obj_t *parent, lv_obj_t *chart, lv_obj_t *ax[3]) {
  for (int i = 0; i < 3; i++) ax[i] = small_label(parent, "");
}
inline void place_axis(lv_obj_t *chart, lv_obj_t *ax[3], int32_t lo, int32_t hi, float scale, const char *unit,
                       bool right = false) {
  char b[16];
  const int32_t v[3] = {hi, (lo + hi) / 2, lo};
  const lv_align_t al[3] = {LV_ALIGN_OUT_LEFT_TOP, LV_ALIGN_OUT_LEFT_MID, LV_ALIGN_OUT_LEFT_BOTTOM};
  const lv_align_t ar[3] = {LV_ALIGN_OUT_RIGHT_TOP, LV_ALIGN_OUT_RIGHT_MID, LV_ALIGN_OUT_RIGHT_BOTTOM};
  for (int i = 0; i < 3; i++) {
    snprintf(b, sizeof(b), "%.0f%s", v[i] / scale, unit);
    lv_label_set_text(ax[i], b);
    lv_obj_align_to(ax[i], chart, right ? ar[i] : al[i], right ? 8 : -8, i == 0 ? -7 : (i == 2 ? 7 : 0));
  }
}

inline void init(lv_obj_t *today_box, lv_obj_t *rooms_box, lv_obj_t *usage_box) {
  if (ch.temps) return;
  // Today: temperatures and setpoints, then heating/cooling minutes per half hour.
  ch.temps = make_chart(today_box, LV_CHART_TYPE_LINE, 64, 36, 668, 236, SLOTS, 5);
  ch.s_lo = lv_chart_add_series(ch.temps, lv_color_hex(0x8A4320), LV_CHART_AXIS_PRIMARY_Y);
  ch.s_hi = lv_chart_add_series(ch.temps, lv_color_hex(0x22557F), LV_CHART_AXIS_PRIMARY_Y);
  ch.s_out = lv_chart_add_series(ch.temps, lv_color_hex(C_OUT), LV_CHART_AXIS_SECONDARY_Y);
  ch.s_ctrl = lv_chart_add_series(ch.temps, lv_color_hex(C_CTRL), LV_CHART_AXIS_PRIMARY_Y);
  make_axis(today_box, ch.temps, ch.t_ax);
  for (int i = 0; i < 3; i++) ch.o_ax[i] = small_label(today_box, "", C_OUT);
  ch.act = make_chart(today_box, LV_CHART_TYPE_STACKED, 64, 292, 668, 64, SLOTS / 3, 0);
  lv_chart_set_axis_range(ch.act, LV_CHART_AXIS_PRIMARY_Y, 0, 30);
  lv_obj_set_style_pad_column(ch.act, 2, 0);
  ch.s_heat = lv_chart_add_series(ch.act, lv_color_hex(C_HEAT), LV_CHART_AXIS_PRIMARY_Y);
  ch.s_cool = lv_chart_add_series(ch.act, lv_color_hex(C_COOL), LV_CHART_AXIS_PRIMARY_Y);

  // Rooms: every room, 24 h.
  ch.rooms = make_chart(rooms_box, LV_CHART_TYPE_LINE, 64, 12, 480, 330, SLOTS, 5);
  for (int r = 0; r < NROOM; r++)
    ch.s_room[r] = lv_chart_add_series(ch.rooms, lv_color_hex(ROOM_COLORS[r]), LV_CHART_AXIS_PRIMARY_Y);
  make_axis(rooms_box, ch.rooms, ch.r_ax);

  // Two weeks: heating and cooling hours per day.
  ch.usage = make_chart(usage_box, LV_CHART_TYPE_BAR, 64, 36, 712, 250, DAYS, 4);
  lv_obj_set_style_pad_column(ch.usage, 14, 0);
  ch.u_heat = lv_chart_add_series(ch.usage, lv_color_hex(C_HEAT), LV_CHART_AXIS_PRIMARY_Y);
  ch.u_cool = lv_chart_add_series(ch.usage, lv_color_hex(C_COOL), LV_CHART_AXIS_PRIMARY_Y);
  make_axis(usage_box, ch.usage, ch.u_ax);
  for (int i = 0; i < DAYS; i++) ch.u_day[i] = small_label(usage_box, "");
}

// Oldest-first copy of a slot ring into chart values, with a y range over everything plotted.
inline void fill(lv_obj_t *c, lv_chart_series_t *ser, const int16_t *a, int32_t &mn, int32_t &mx) {
  static int32_t v[SLOTS];
  for (int k = 0; k < SLOTS; k++) {
    const int16_t x = a[(work.slot + 1 + k) % SLOTS];
    v[k] = x == NONE ? LV_CHART_POINT_NONE : x;
    if (x != NONE) { mn = std::min<int32_t>(mn, x); mx = std::max<int32_t>(mx, x); }
  }
  lv_chart_set_series_values(c, ser, v, SLOTS);
}

inline void temp_range(lv_obj_t *c, lv_obj_t *ax[3], int32_t mn, int32_t mx,
                       lv_chart_axis_t axis = LV_CHART_AXIS_PRIMARY_Y, bool right = false) {
  if (mn > mx) { mn = 600; mx = 800; }
  int32_t lo = (int32_t) std::floor((mn - 10) / 20.0) * 20, hi = (int32_t) std::ceil((mx + 10) / 20.0) * 20;
  if (hi - lo < 60) { const int32_t mid = (lo + hi) / 2; lo = mid - 30; hi = mid + 30; }
  if ((hi - lo) % 40) hi += 20;  // even span, so the middle label is a whole degree
  lv_chart_set_axis_range(c, axis, lo, hi);
  place_axis(c, ax, lo, hi, 10.0f, "°", right);
}

inline void refresh() {
  if (!ch.temps || work.magic != MAGIC) return;
  int32_t mn = INT32_MAX, mx = INT32_MIN;
  fill(ch.temps, ch.s_lo, work.lo, mn, mx);
  fill(ch.temps, ch.s_hi, work.hi, mn, mx);
  fill(ch.temps, ch.s_ctrl, work.ctrl, mn, mx);
  temp_range(ch.temps, ch.t_ax, mn, mx);
  int32_t omn = INT32_MAX, omx = INT32_MIN;  // outside gets its own scale, on the right
  fill(ch.temps, ch.s_out, work.out, omn, omx);
  temp_range(ch.temps, ch.o_ax, omn, omx, LV_CHART_AXIS_SECONDARY_Y, true);
  lv_chart_refresh(ch.temps);

  static int32_t h[SLOTS / 3], c[SLOTS / 3];
  for (int k = 0; k < SLOTS / 3; k++) {
    h[k] = c[k] = 0;
    for (int j = 0; j < 3; j++) {
      const int i = (work.slot + 1 + k * 3 + j) % SLOTS;
      h[k] += work.heat[i];
      c[k] += work.cool[i];
    }
  }
  lv_chart_set_series_values(ch.act, ch.s_heat, h, SLOTS / 3);
  lv_chart_set_series_values(ch.act, ch.s_cool, c, SLOTS / 3);
  lv_chart_refresh(ch.act);

  mn = INT32_MAX; mx = INT32_MIN;
  for (int r = 0; r < NROOM; r++) fill(ch.rooms, ch.s_room[r], work.room[r], mn, mx);
  temp_range(ch.rooms, ch.r_ax, mn, mx);
  lv_chart_refresh(ch.rooms);

  static int32_t uh[DAYS], uc[DAYS];
  int32_t umax = 60;  // at least 1 h of scale
  static const char *const DOW[7] = {"Th", "Fr", "Sa", "Su", "Mo", "Tu", "We"};  // 1970-01-01 was a Thursday
  const int32_t slot_w = 712 / DAYS;
  for (int k = 0; k < DAYS; k++) {
    const int32_t day = work.day - (DAYS - 1) + k;
    const int i = ((day % DAYS) + DAYS) % DAYS;
    uh[k] = work.day_heat[i];
    uc[k] = work.day_cool[i];
    umax = std::max(umax, std::max(uh[k], uc[k]));
    lv_label_set_text(ch.u_day[k], k == DAYS - 1 ? "Today" : DOW[((day % 7) + 7) % 7]);
    lv_obj_align_to(ch.u_day[k], ch.usage, LV_ALIGN_OUT_BOTTOM_LEFT, k * slot_w + slot_w / 2 - 9, 6);
  }
  const int32_t top = ((umax + 59) / 60) * 60;
  lv_chart_set_axis_range(ch.usage, LV_CHART_AXIS_PRIMARY_Y, 0, top);
  lv_chart_set_series_values(ch.usage, ch.u_heat, uh, DAYS);
  lv_chart_set_series_values(ch.usage, ch.u_cool, uc, DAYS);
  place_axis(ch.usage, ch.u_ax, 0, top, 60.0f, " h");
  lv_chart_refresh(ch.usage);
}

// Totals over the last n days (including today), in minutes; outdoor mean in °F (NAN if none).
inline void totals(int n, float &heat_h, float &cool_h, float &blower_h, float &out_f) {
  int32_t h = 0, c = 0, b = 0, os = 0, on = 0;
  for (int k = 0; k < n && k < DAYS; k++) {
    const int i = (((work.day - k) % DAYS) + DAYS) % DAYS;
    h += work.day_heat[i];
    c += work.day_cool[i];
    b += work.day_blower[i];
    if (work.day_out[i] != NONE) { os += work.day_out[i]; on++; }
  }
  heat_h = h / 60.0f;
  cool_h = c / 60.0f;
  blower_h = b / 60.0f;
  out_f = on ? os / 10.0f / on : NAN;
}

}  // namespace hist
