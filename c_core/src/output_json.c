/*
 * output_json.c
 * 결과 요약을 JSON 파일로 저장한다.
 *
 * [JSON 작성기 원리]
 *   JSON은 { "이름": 값, ... } 객체와 [ 값, ... ] 배열이 겹겹이 들어 있는 형식이다.
 *   같은 겹 안에서 두 번째 항목부터는 앞에 쉼표를 찍어야 하므로,
 *   겹(depth)마다 "이미 항목을 썼는지"를 has_item 배열에 기억해 둔다.
 */
#include <stdio.h>
#include <math.h>

#include "output_json.h"
#include "evac_alert.h"
#include "evac_route.h"
#include "suppression.h"
#include "daylight.h"
#include "season.h"
#include "wf_config.h"
#include "util.h"
#include "log.h"

/* ================================================================
 * JSON 작성기
 * ================================================================ */

/* JSON 파일을 연다. 성공 1, 실패 0 */
int json_open(JsonWriter *w, const char *path)
{
    int i;

    w->fp = fopen(path, "w");
    w->depth = 0;
    for (i = 0; i < JSON_MAX_DEPTH; i++) {
        w->has_item[i] = 0;
    }
    if (w->fp == NULL) {
        log_error("JSON 파일을 만들 수 없음: %s", path);
        return 0;
    }
    return 1;
}

/* 파일을 닫는다. 쓰는 중 오류가 있었으면 0 */
int json_close(JsonWriter *w)
{
    int had_error;

    if (w->fp == NULL) {
        return 0;
    }
    fputc('\n', w->fp);
    had_error = ferror(w->fp);
    if (fclose(w->fp) != 0) {
        had_error = 1;
    }
    w->fp = NULL;
    return !had_error;
}

/* 들여쓰기 (겹 하나당 공백 2칸) */
static void write_indent(JsonWriter *w)
{
    int i;
    for (i = 0; i < w->depth; i++) {
        fputs("  ", w->fp);
    }
}

/* 문자열을 JSON 규칙에 맞게 따옴표로 감싸 쓴다. (" \ 와 제어 문자는 이스케이프) */
static void write_escaped(JsonWriter *w, const char *text)
{
    const unsigned char *p = (const unsigned char *)text;

    fputc('"', w->fp);
    for (; *p != '\0'; p++) {
        if (*p == '"') {
            fputs("\\\"", w->fp);
        } else if (*p == '\\') {
            fputs("\\\\", w->fp);
        } else if (*p == '\n') {
            fputs("\\n", w->fp);
        } else if (*p < 0x20) {
            fprintf(w->fp, "\\u%04x", (unsigned int)*p);
        } else {
            fputc(*p, w->fp);   /* 한글 등 UTF-8 바이트는 그대로 쓴다 */
        }
    }
    fputc('"', w->fp);
}

/* 새 항목을 쓰기 전 준비: 필요하면 쉼표, 줄바꿈, 들여쓰기, "이름": */
static void begin_item(JsonWriter *w, const char *key)
{
    if (w->depth > 0) {
        if (w->has_item[w->depth]) {
            fputc(',', w->fp);
        }
        fputc('\n', w->fp);
        write_indent(w);
    }
    w->has_item[w->depth] = 1;
    if (key != NULL) {
        write_escaped(w, key);
        fputs(": ", w->fp);
    }
}

/* 겹을 하나 연다: { 또는 [ */
static void open_container(JsonWriter *w, const char *key, char bracket)
{
    begin_item(w, key);
    fputc(bracket, w->fp);
    if (w->depth < JSON_MAX_DEPTH - 1) {
        w->depth++;
        w->has_item[w->depth] = 0;
    }
}

/* 겹을 하나 닫는다: } 또는 ] */
static void close_container(JsonWriter *w, char bracket)
{
    int had_items = w->has_item[w->depth];
    if (w->depth > 0) {
        w->depth--;
    }
    if (had_items) {
        fputc('\n', w->fp);
        write_indent(w);
    }
    fputc(bracket, w->fp);
}

void json_begin_object(JsonWriter *w, const char *key) { open_container(w, key, '{'); }
void json_end_object(JsonWriter *w)                    { close_container(w, '}'); }
void json_begin_array(JsonWriter *w, const char *key)  { open_container(w, key, '['); }
void json_end_array(JsonWriter *w)                     { close_container(w, ']'); }

void json_string(JsonWriter *w, const char *key, const char *value)
{
    begin_item(w, key);
    write_escaped(w, value);
}

/* 실수 저장. JSON에는 NaN·무한대가 없으므로 null로 쓴다. */
void json_number(JsonWriter *w, const char *key, double value)
{
    begin_item(w, key);
    if (isfinite(value)) {
        fprintf(w->fp, "%.10g", value);
    } else {
        fputs("null", w->fp);
    }
}

void json_int(JsonWriter *w, const char *key, int value)
{
    begin_item(w, key);
    fprintf(w->fp, "%d", value);
}

void json_bool(JsonWriter *w, const char *key, int value)
{
    begin_item(w, key);
    fputs(value ? "true" : "false", w->fp);
}

/* ================================================================
 * 결과 요약 저장
 * ================================================================ */

/*
 * (8단계) 낮/밤 정보: 설정값과 시뮬레이션 기간의 일몰·박명·일출 시각.
 * GUI는 이 시각으로 지도를 어둡게 하고 재생 시계에 해·달을 표시한다.
 */
static void write_daylight_json(JsonWriter *w, const Scenario *sc, double end_min)
{
    DayEvent events[MAX_DAY_EVENTS];
    int      count = sc->daylight.enabled ? find_day_events(sc, end_min, events, MAX_DAY_EVENTS) : 0;
    int      i;
    char     clock[8];

    json_begin_object(w, "daylight");
    json_bool(w, "enabled", sc->daylight.enabled);
    json_number(w, "latitude_deg", sc->daylight.latitude_deg);
    json_number(w, "longitude_deg", sc->daylight.longitude_deg);
    json_number(w, "utc_offset_h", sc->daylight.utc_offset_h);
    json_number(w, "night_walk_factor", sc->daylight.night_walk_factor);
    json_bool(w, "heli_day_only", sc->daylight.heli_day_only);
    json_number(w, "start_sun_elevation_deg", solar_elevation_deg(sc, 0.0));
    json_begin_array(w, "events");
    for (i = 0; i < count; i++) {
        format_clock_at(sc, events[i].time_min, clock, sizeof(clock));
        json_begin_object(w, NULL);
        json_string(w, "type", day_event_key(events[i].type));
        json_string(w, "label", day_event_label(events[i].type));
        json_number(w, "time_min", events[i].time_min);
        json_string(w, "clock", clock);
        json_end_object(w);
    }
    json_end_array(w);
    json_end_object(w);
}

/*
 * (9단계) 계절 정보: 적용한 계절, 평년 기상 재료, 눈 경계.
 * GUI는 이 계절로 지도 색(봄 새순·여름 짙은 녹음·가을 단풍·겨울 눈)을 바꾼다.
 */
static void write_season_json(JsonWriter *w, const Scenario *sc)
{
    const SeasonClimate *c = season_climate(season_effective(sc));

    json_begin_object(w, "season");
    json_string(w, "key", season_key(season_effective(sc)));
    json_string(w, "label", c != NULL ? c->label : "");
    json_bool(w, "weather_from_season", sc->weather_mode == WEATHER_SEASON);
    json_number(w, "snow_line_m", season_snow_line(sc));
    json_int(w, "snow_cells", count_snow_cells(sc));
    json_number(w, "snow_walk_factor", sc->season.snow_walk_factor);
    if (c != NULL) {
        json_number(w, "temp_mean_c", c->temp_mean_c);
        json_number(w, "temp_range_c", c->temp_range_c);
        json_number(w, "rh_mean_pct", c->rh_mean_pct);
        json_number(w, "wind_mean_ms", c->wind_mean_ms);
        json_number(w, "wind_dir_deg", c->wind_dir_deg);
    }
    json_end_object(w);
}

/*
 * summary.json: 시나리오 정보, 격자 정보, 최종 결과, 생성한 파일 목록.
 * Python GUI는 이 파일을 먼저 읽고, 여기에 적힌 파일 이름으로 나머지 결과를 찾는다.
 */
int write_summary_json(const char *path, const Scenario *sc, const SimResult *res,
                       const ResultFlags *flags, double elapsed_sec)
{
    JsonWriter w;
    char       start_text[32];
    int        i;

    if (!json_open(&w, path)) {
        return 0;
    }
    format_datetime(&sc->start_time, start_text, sizeof(start_text));

    json_begin_object(&w, NULL);
    json_string(&w, "engine_version", WF_VERSION);

    json_begin_object(&w, "scenario");
    json_string(&w, "name", sc->name);
    json_string(&w, "scenario_file", sc->scenario_path);
    json_string(&w, "start_datetime", start_text);
    json_number(&w, "duration_min", sc->sim.duration_min);
    json_number(&w, "time_step_min", sc->sim.time_step_min);
    json_number(&w, "output_interval_min", sc->sim.output_interval_min);
    json_int(&w, "random_seed", (int)sc->sim.random_seed);
    json_bool(&w, "spotting_enabled", sc->sim.spotting_enabled);
    json_string(&w, "weather_mode", sc->weather_mode == WEATHER_FIXED ? "fixed"
                                    : sc->weather_mode == WEATHER_SEASON ? "season" : "file");
    json_string(&w, "weather_file", sc->weather_file);
    json_end_object(&w);

    write_daylight_json(&w, sc, res->end_time_min > 0.0 ? res->end_time_min : sc->sim.duration_min);
    write_season_json(&w, sc);

    json_begin_object(&w, "grid");
    json_int(&w, "width", sc->grid.width);
    json_int(&w, "height", sc->grid.height);
    json_number(&w, "cell_size_m", sc->grid.cell_size_m);
    json_number(&w, "xll", sc->grid.xll);
    json_number(&w, "yll", sc->grid.yll);
    json_string(&w, "elevation_file", sc->elevation_file);
    json_string(&w, "fuel_file", sc->fuel_file);
    json_string(&w, "fuel_model_file", sc->fuel_model_file);
    json_end_object(&w);

    json_begin_object(&w, "trails");
    json_string(&w, "trail_file", sc->trail_file);
    json_string(&w, "hiker_file", sc->hiker_file);
    json_int(&w, "node_count", sc->trails.node_count);
    json_int(&w, "edge_count", sc->trails.edge_count);
    json_int(&w, "hiker_count", sc->hiker_count);
    json_end_object(&w);

    json_begin_array(&w, "ignitions");
    for (i = 0; i < sc->ignition_count; i++) {
        json_begin_object(&w, NULL);
        json_int(&w, "x", sc->ignitions[i].x);
        json_int(&w, "y", sc->ignitions[i].y);
        json_number(&w, "time_min", sc->ignitions[i].time_min);
        json_end_object(&w);
    }
    json_end_array(&w);

    json_begin_object(&w, "result");
    json_int(&w, "burned_cells", res->burned_cells);
    json_number(&w, "burned_area_ha", res->final_area_ha);
    json_int(&w, "spot_fires", res->spot_fire_count);
    json_number(&w, "max_spread_rate_m_min", res->max_spread_rate);
    json_number(&w, "end_time_min", res->end_time_min);
    json_bool(&w, "fire_out", res->fire_out);
    json_number(&w, "elapsed_sec", elapsed_sec);
    json_end_object(&w);

    json_begin_object(&w, "files");
    json_string(&w, "arrival_time", "arrival_time.csv");
    json_string(&w, "burnout_time", "burnout_time.csv");
    json_string(&w, "fire_events", "fire_events.csv");
    json_string(&w, "stats", "stats.csv");
    json_string(&w, "log", "run.log");
    if (flags->evacuation) {
        json_string(&w, "evacuation", "evacuation.json");
    }
    if (flags->suppression) {
        json_string(&w, "suppression", "suppression.json");
    }
    if (flags->montecarlo) {
        json_string(&w, "mc_summary", "mc_summary.json");
        json_string(&w, "burn_probability", "burn_probability.csv");
        json_string(&w, "arrival_early", "arrival_early.csv");
        if (flags->evacuation) {
            json_string(&w, "evacuation_mc", "evacuation_mc.json");
        }
    }
    json_end_object(&w);

    json_end_object(&w);

    if (!json_close(&w)) {
        log_error("JSON 저장 중 오류: %s", path);
        return 0;
    }
    return 1;
}

/* ================================================================
 * 대피 결과 저장
 * ================================================================ */

/* 안전 여유: 불이 오지 않으면 null */
static void json_margin(JsonWriter *w, const char *key, double margin)
{
    if (margin_is_unlimited(margin)) {
        begin_item(w, key);
        fputs("null", w->fp);
    } else {
        json_number(w, key, margin);
    }
}

/* 등산객 한 팀의 결과 */
static void write_hiker_json(JsonWriter *w, const Scenario *sc, const Hiker *h)
{
    const TrailGraph *g = &sc->trails;
    int               i;

    json_begin_object(w, NULL);
    json_int(w, "id", h->id);
    json_string(w, "name", h->name);
    json_int(w, "group_size", h->group_size);
    json_number(w, "speed_kmh", h->speed_kmh);
    json_int(w, "start_node", g->nodes[h->start_node].id);
    json_string(w, "start_name", g->nodes[h->start_node].name);
    json_bool(w, "needs_evacuation", time_is_set(h->depart_time_min));
    json_number(w, "dark_walk_min", h->dark_walk_min);
    json_number(w, "depart_time_min", time_is_set(h->depart_time_min) ? h->depart_time_min : -1.0);
    json_number(w, "finish_time_min", time_is_set(h->finish_time_min) ? h->finish_time_min : -1.0);
    json_string(w, "status", hiker_status_name(h->status));
    json_bool(w, "at_risk", hiker_is_at_risk(sc, h));

    json_begin_object(w, "route");
    json_bool(w, "found", h->route.found);
    if (h->route.found) {
        json_int(w, "exit_node", g->nodes[h->route.exit_node].id);
        json_string(w, "exit_name", g->nodes[h->route.exit_node].name);
        json_number(w, "travel_time_min", h->route.travel_time_min);
        json_margin(w, "min_margin_min", h->route.min_margin_min);
        json_number(w, "smoke_min", h->route.smoke_min);
        json_begin_array(w, "nodes");
        for (i = 0; i < h->route.node_count; i++) {
            json_int(w, NULL, g->nodes[h->route.nodes[i]].id);
        }
        json_end_array(w);
    }
    json_end_object(w);

    /* 1분 간격 기록: [시각, x, y, 경보 단계 번호, 남은 시간, 상태 번호] — 파일 크기를 줄이려고 배열로 저장 */
    json_begin_array(w, "samples");
    for (i = 0; i < h->sample_count; i++) {
        const HikerSample *s = &h->samples[i];
        begin_item(w, NULL);
        fprintf(w->fp, "[%.1f, %.2f, %.2f, %d, %.1f, %d]", s->time_min, s->x, s->y,
                (int)s->alert, s->remaining_min, (int)s->status);
    }
    json_end_array(w);
    json_end_object(w);
}

/* evacuation.json: 경보 기준, 요약, 등산객별 경로·출발·도착·안전 여유·1분 간격 상태 */
int write_evacuation_json(const char *path, const Scenario *sc, const EvacSummary *summary)
{
    JsonWriter w;
    int        i;

    if (!json_open(&w, path)) {
        return 0;
    }
    json_begin_object(&w, NULL);

    json_begin_object(&w, "settings");
    json_number(&w, "caution_min", sc->alert.caution_min);
    json_number(&w, "prepare_min", sc->alert.prepare_min);
    json_number(&w, "immediate_min", sc->alert.immediate_min);
    json_number(&w, "check_radius_m", sc->alert.check_radius_m);
    json_number(&w, "notify_delay_min", sc->alert.notify_delay_min);
    json_number(&w, "safe_margin_min", sc->alert.safe_margin_min);
    json_number(&w, "danger_radius_m", sc->alert.danger_radius_m);
    json_end_object(&w);

    json_begin_object(&w, "summary");
    json_int(&w, "hikers", summary->hikers);
    json_int(&w, "people", summary->people);
    json_int(&w, "evacuated", summary->evacuated);
    json_int(&w, "safe", summary->safe);
    json_int(&w, "trapped", summary->trapped);
    json_int(&w, "at_risk_hikers", summary->at_risk_hikers);
    json_int(&w, "at_risk_people", summary->at_risk_people);
    json_end_object(&w);

    json_begin_array(&w, "sample_columns");
    json_string(&w, NULL, "time_min");
    json_string(&w, NULL, "x");
    json_string(&w, NULL, "y");
    json_string(&w, NULL, "alert");
    json_string(&w, NULL, "remaining_min");
    json_string(&w, NULL, "status");
    json_end_array(&w);
    json_begin_array(&w, "alert_levels");
    for (i = ALERT_NONE; i <= ALERT_ISOLATED; i++) {
        json_string(&w, NULL, alert_level_name((AlertLevel)i));
    }
    json_end_array(&w);
    json_begin_array(&w, "status_names");
    for (i = HIKER_HIKING; i <= HIKER_TRAPPED; i++) {
        json_string(&w, NULL, hiker_status_name((HikerStatus)i));
    }
    json_end_array(&w);

    json_begin_array(&w, "hikers");
    for (i = 0; i < sc->hiker_count; i++) {
        write_hiker_json(&w, sc, &sc->hikers[i]);
    }
    json_end_array(&w);

    json_end_object(&w);
    if (!json_close(&w)) {
        log_error("JSON 저장 중 오류: %s", path);
        return 0;
    }
    return 1;
}

/* ================================================================
 * 진화 전략 결과 저장
 * ================================================================ */

/* 셀 번호 목록을 [[x, y], ...] 배열로 쓴다. */
static void write_cell_list(JsonWriter *w, const char *key, const IntArray *cells, int width)
{
    int i;
    json_begin_array(w, key);
    for (i = 0; i < cells->count; i++) {
        begin_item(w, NULL);
        fprintf(w->fp, "[%d, %d]", cells->data[i] % width, cells->data[i] / width);
    }
    json_end_array(w);
}

/* 방화선 계획 하나: 셀 수, 피해 가치(전/후), 셀 목록, 단계별 기록 */
static void write_firebreak_plan(JsonWriter *w, const char *key, const FirebreakPlan *fb, int width)
{
    int i;

    json_begin_object(w, key);
    json_int(w, "cell_count", fb->cells.count);
    json_bool(w, "searched_with_helicopters", fb->searched_with_helicopters);
    json_number(w, "damage_without", fb->damage_without);
    json_number(w, "damage_with", fb->damage_with);
    write_cell_list(w, "cells", &fb->cells, width);
    json_begin_array(w, "steps");
    for (i = 0; i < fb->step_count; i++) {
        const FirebreakStep *step = &fb->steps[i];
        json_begin_object(w, NULL);
        json_int(w, "center_x", step->center_x);
        json_int(w, "center_y", step->center_y);
        json_int(w, "cells_added", step->cells_added);
        json_number(w, "score", step->score);
        json_number(w, "damage_before", step->damage_before);
        json_number(w, "damage_after", step->damage_after);
        json_end_object(w);
    }
    json_end_array(w);
    json_end_object(w);
}

/*
 * suppression.json: 진화 자원 설정, 방화선 셀과 최적화 단계 기록, 전략 4가지 비교 결과
 * (전략별 도착·전소 격자 파일 이름, 헬기 살수 기록 포함)
 */
int write_suppression_json(const char *path, const Scenario *sc, const SuppressionReport *report)
{
    const FirebreakPlan *fb = &report->firebreak;
    JsonWriter           w;
    char                 name[WF_PATH_MAX];
    int                  i, k;

    if (!json_open(&w, path)) {
        return 0;
    }
    json_begin_object(&w, NULL);

    json_begin_object(&w, "settings");
    json_int(&w, "firebreak_cells", sc->supp.firebreak_cells);
    json_number(&w, "firebreak_ready_min", sc->supp.firebreak_ready_min);
    json_int(&w, "helicopters", sc->supp.helicopters);
    json_int(&w, "heli_radius_cells", sc->supp.heli_radius_cells);
    json_number(&w, "heli_interval_min", sc->supp.heli_interval_min);
    json_number(&w, "heli_effect_min", sc->supp.heli_effect_min);
    json_number(&w, "first_drop_min", first_helicopter_time(sc));
    json_number(&w, "trail_cell_weight", TRAIL_CELL_WEIGHT);
    json_end_object(&w);

    write_firebreak_plan(&w, "firebreak", fb, sc->grid.width);                                   /* 헬기 없이 고름 */
    write_firebreak_plan(&w, "firebreak_with_helicopters", &report->firebreak_with_heli, sc->grid.width); /* 헬기 고려 */

    json_begin_array(&w, "strategies");
    for (i = 0; i < STRATEGY_COUNT; i++) {
        const StrategyResult *s = &report->strategies[i];
        json_begin_object(&w, NULL);
        json_string(&w, "key", s->key);
        json_string(&w, "name", s->name);
        json_bool(&w, "use_firebreak", s->use_firebreak);
        json_bool(&w, "use_helicopters", s->use_helicopters);
        if (s->firebreak != NULL) {
            write_cell_list(&w, "firebreak_cells", &s->firebreak->cells, sc->grid.width);  /* 이 전략의 방화선 */
        }
        json_number(&w, "burned_area_ha", s->burned_area_ha);
        json_int(&w, "burned_cells", s->burned_cells);
        json_number(&w, "reduction_pct", s->reduction_pct);
        json_number(&w, "trail_burned_km", s->trail_burned_km);
        json_int(&w, "spot_fires", s->spot_fires);
        json_int(&w, "at_risk_hikers", s->evac.at_risk_hikers);
        json_int(&w, "at_risk_people", s->evac.at_risk_people);
        json_int(&w, "trapped_hikers", s->evac.trapped);
        json_int(&w, "heli_grounded", s->heli_grounded);
        snprintf(name, sizeof(name), "suppression_%s_arrival.csv", s->key);
        json_string(&w, "arrival_file", name);
        snprintf(name, sizeof(name), "suppression_%s_burnout.csv", s->key);
        json_string(&w, "burnout_file", name);
        json_begin_array(&w, "drops");          /* [시각, x, y] */
        for (k = 0; k < s->drop_count; k++) {
            begin_item(&w, NULL);
            fprintf(w.fp, "[%.1f, %d, %d]", s->drops[k].time_min, s->drops[k].x, s->drops[k].y);
        }
        json_end_array(&w);
        json_end_object(&w);
    }
    json_end_array(&w);

    json_end_object(&w);
    if (!json_close(&w)) {
        log_error("JSON 저장 중 오류: %s", path);
        return 0;
    }
    return 1;
}

/* ================================================================
 * 몬테카를로 결과 저장
 * ================================================================ */

static void write_evac_counts(JsonWriter *w, const char *key, const EvacSummary *e)
{
    json_begin_object(w, key);
    json_int(w, "evacuated", e->evacuated);
    json_int(w, "safe", e->safe);
    json_int(w, "trapped", e->trapped);
    json_int(w, "at_risk_hikers", e->at_risk_hikers);
    json_int(w, "at_risk_people", e->at_risk_people);
    json_end_object(w);
}

/*
 * mc_summary.json: 반복 횟수, 기상 오차 설정, 피해 면적 통계, 회차별 [시드, 풍속 오차, 풍향 오차, 습도 오차, 면적],
 * 기본 예측과 보수적 예측의 대피 결과 비교 (등산객이 있을 때)
 */
int write_monte_carlo_json(const char *path, const Scenario *sc, const MonteCarloResult *mc,
                           const EvacSummary *normal_evac, const EvacSummary *conservative_evac)
{
    JsonWriter w;
    int        i;

    if (!json_open(&w, path)) {
        return 0;
    }
    json_begin_object(&w, NULL);
    json_int(&w, "runs", mc->runs);
    json_int(&w, "base_seed", (int)mc->base_seed);
    json_number(&w, "early_percentile", MC_EARLY_PERCENTILE);
    json_int(&w, "early_rank", mc->early_rank);

    json_begin_object(&w, "weather_error_sd");
    json_number(&w, "wind_speed_ms", sc->mc.wind_speed_sd);
    json_number(&w, "wind_dir_deg", sc->mc.wind_dir_sd_deg);
    json_number(&w, "rh_pct", sc->mc.rh_sd);
    json_end_object(&w);

    json_begin_object(&w, "area_ha");
    json_number(&w, "mean", mc->mean_area);
    json_number(&w, "sd", mc->sd_area);
    json_number(&w, "min", mc->min_area);
    json_number(&w, "p10", mc->p10_area);
    json_number(&w, "p50", mc->p50_area);
    json_number(&w, "p90", mc->p90_area);
    json_number(&w, "max", mc->max_area);
    json_end_object(&w);

    json_begin_array(&w, "run_columns");
    json_string(&w, NULL, "seed");
    json_string(&w, NULL, "wind_speed_offset");
    json_string(&w, NULL, "wind_dir_offset");
    json_string(&w, NULL, "rh_offset");
    json_string(&w, NULL, "area_ha");
    json_end_array(&w);
    json_begin_array(&w, "runs_detail");
    for (i = 0; i < mc->runs; i++) {
        begin_item(&w, NULL);
        fprintf(w.fp, "[%u, %.3f, %.2f, %.2f, %.2f]", mc->seeds[i], mc->offsets[i].wind_speed_ms,
                mc->offsets[i].wind_dir_deg, mc->offsets[i].rh_pct, mc->areas[i]);
    }
    json_end_array(&w);

    if (normal_evac != NULL && conservative_evac != NULL) {
        json_begin_object(&w, "evacuation_compare");
        write_evac_counts(&w, "normal", normal_evac);
        write_evac_counts(&w, "conservative", conservative_evac);
        json_end_object(&w);
    }

    json_end_object(&w);
    if (!json_close(&w)) {
        log_error("JSON 저장 중 오류: %s", path);
        return 0;
    }
    return 1;
}
