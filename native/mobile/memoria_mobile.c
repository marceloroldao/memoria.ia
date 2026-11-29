#include "memoria_mobile.h"
#include "semantic_kernel.h"
#include "trajectory_json_adapter.h"
#include "episodic_kernel.h"
#include "relation_extractor.h"
#include "relation_adapter.h"
#include "temporal_state_adapter.h"
#include "mobile_persistence.h"
#include "diagnostic_export.h"
#include "memory_space.h"
#include "lineage_state.h"
#include "semantic_consolidation_state.h"
#include "semantic_consolidation_request.h"
#include "concept_runtime_state.h"
#include "concept_query_rewrite.h"
#include "structural_text_runtime.h"

#include <ctype.h>
#include <errno.h>
#include <limits.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <strings.h>
#include <time.h>

#define INITIAL_TURN_CAPACITY 256u
#define INITIAL_EPISODE_CAPACITY 256u
#define INITIAL_MEMORY_INDEX_CAPACITY 1024u
#define MAX_RELATIONS_PER_TURN MEMORIA_PERSIST_MAX_RELATIONS
#define STRUCTURAL_MAX_WITHIN_DISTANCE 8u
#define STRUCTURAL_MAX_EVENT_LAG 4u
#define STRUCTURAL_FORGETTING_RATE 0.01

typedef memoria_persist_turn turn_row;
typedef memoria_persist_episode episode_row;

typedef struct memory_index_slot {
    uint64_t hash;
    size_t turn_index;
    int relation_index;
    unsigned char occupied;
} memory_index_slot;

typedef struct temporal_candidate {
    size_t turn_index;
    /* Zero is unparsed, SIZE_MAX is not an observation, otherwise one-based. */
    size_t attribute_slot;
} temporal_candidate;

typedef struct temporal_session {
    const char *namespace_id;
    temporal_candidate *candidates;
    size_t count;
    size_t capacity;
    size_t processed_turns;
    memoria_relation *attributes;
    size_t attribute_count;
    size_t attribute_capacity;
    long prepared_through;
    size_t prepared_count;
} temporal_session;

typedef struct temporal_history {
    temporal_session *sessions;
    size_t count;
    size_t capacity;
} temporal_history;

struct memoria_mobile_handle {
    char *data_dir;
    char *organization_id;
    memoria_persistence *persistence;
    memoria_concept_runtime *concept_runtime;
    memoria_structural_text_runtime *structural_text_runtime;
    turn_row *turns;
    size_t turn_count;
    size_t turn_capacity;
    memoria_semantic_source *semantic_sources;
    size_t semantic_capacity;
    memory_index_slot *memory_index;
    size_t memory_index_capacity;
    size_t memory_index_count;
    temporal_history temporal_history;
    episode_row *episodes;
    size_t episode_count;
    size_t episode_capacity;
    unsigned long sequence;
};

static char *dup_string(const char *value) {
    size_t size;
    char *copy;
    if (!value) return NULL;
    size = strlen(value) + 1;
    copy = (char *)malloc(size);
    if (copy) memcpy(copy, value, size);
    return copy;
}

static char *buffer_to_string(memoria_mobile_buffer input) {
    char *s;
    if (!input.data || input.size == 0) return NULL;
    s = (char *)malloc(input.size + 1);
    if (!s) return NULL;
    memcpy(s, input.data, input.size);
    s[input.size] = 0;
    return s;
}

static char *utc_now_iso8601(void) {
    time_t now;
    struct tm utc;
    char buf[32];
    now = time(NULL);
    if (now == (time_t)-1) return NULL;
#if defined(_WIN32)
    if (gmtime_s(&utc, &now) != 0) return NULL;
#else
    if (!gmtime_r(&now, &utc)) return NULL;
#endif
    if (strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%SZ", &utc) == 0) return NULL;
    return dup_string(buf);
}

static char *json_string(const char *json, const char *key) {
    char pattern[96];
    const char *p, *q;
    char *out;
    size_t n;
    snprintf(pattern, sizeof(pattern), "\"%s\"", key);
    p = strstr(json, pattern);
    if (!p) return NULL;
    p = strchr(p + strlen(pattern), ':');
    if (!p) return NULL;
    ++p;
    while (*p == ' ' || *p == '\t' || *p == '\n' || *p == '\r') ++p;
    if (*p != '\"') return NULL;
    ++p;
    q = p;
    while (*q && *q != '\"') {
        if (*q == '\\' && q[1]) q += 2;
        else ++q;
    }
    if (*q != '\"') return NULL;
    n = (size_t)(q - p);
    out = (char *)malloc(n + 1);
    if (!out) return NULL;
    memcpy(out, p, n);
    out[n] = 0;
    return out;
}

#define MAX_CORRECTIONS 16u
#define MAX_PARENTS MEMORIA_PERSIST_MAX_PARENTS

static size_t json_string_array(const char *json, const char *key, char **out, size_t cap) {
    char pattern[96];
    const char *p;
    size_t count = 0;
    if (!json || !key || !out || !cap) return 0;
    snprintf(pattern, sizeof(pattern), "\"%s\"", key);
    p = strstr(json, pattern);
    if (!p) return 0;
    p = strchr(p + strlen(pattern), ':');
    if (!p) return 0;
    ++p;
    while (*p && isspace((unsigned char)*p)) ++p;
    if (*p != '[') return 0;
    ++p;
    while (*p) {
        const char *q;
        char *value;
        size_t n, w = 0;
        while (*p && (isspace((unsigned char)*p) || *p == ',')) ++p;
        if (*p == ']') break;
        if (*p != '"' || count >= cap) return 0;
        ++p;
        q = p;
        while (*q && *q != '"') {
            if (*q == '\\' && q[1]) q += 2;
            else ++q;
        }
        if (*q != '"') return 0;
        n = (size_t)(q - p);
        value = (char *)malloc(n + 1u);
        if (!value) return 0;
        while (p < q) {
            if (*p == '\\' && p + 1 < q) ++p;
            value[w++] = *p++;
        }
        value[w] = 0;
        out[count++] = value;
        p = q + 1;
    }
    return count;
}

static void free_string_array(char **values, size_t count) {
    size_t i;
    if (!values) return;
    for (i = 0; i < count; ++i) free(values[i]);
}

static long json_long(const char *json, const char *key, long fallback) {
    char pattern[96];
    const char *p;
    char *end = NULL;
    long v;
    snprintf(pattern, sizeof(pattern), "\"%s\"", key);
    p = strstr(json, pattern);
    if (!p) return fallback;
    p = strchr(p + strlen(pattern), ':');
    if (!p) return fallback;
    v = strtol(p + 1, &end, 10);
    return end == p + 1 ? fallback : v;
}

static double json_double(const char *json, const char *key, double fallback) {
    char pattern[96];
    const char *p;
    char *end = NULL;
    double v;
    snprintf(pattern, sizeof(pattern), "\"%s\"", key);
    p = strstr(json, pattern);
    if (!p) return fallback;
    p = strchr(p + strlen(pattern), ':');
    if (!p) return fallback;
    v = strtod(p + 1, &end);
    return end == p + 1 ? fallback : v;
}

static char *json_escape(const char *s) {
    size_t i, n = 0;
    char *out, *p;
    if (!s) return dup_string("");
    for (i = 0; s[i]; ++i)
        n += (s[i] == '\"' || s[i] == '\\' || s[i] == '\n' || s[i] == '\r' || s[i] == '\t') ? 2 : 1;
    out = (char *)malloc(n + 1);
    if (!out) return NULL;
    p = out;
    for (i = 0; s[i]; ++i) {
        switch (s[i]) {
            case '\"': *p++ = '\\'; *p++ = '\"'; break;
            case '\\': *p++ = '\\'; *p++ = '\\'; break;
            case '\n': *p++ = '\\'; *p++ = 'n'; break;
            case '\r': *p++ = '\\'; *p++ = 'r'; break;
            case '\t': *p++ = '\\'; *p++ = 't'; break;
            default: *p++ = s[i];
        }
    }
    *p = 0;
    return out;
}

static memoria_mobile_status set_response(memoria_mobile_buffer *out, const char *json, memoria_mobile_status status) {
    size_t n;
    uint8_t *data;
    if (!out || !json) return MEMORIA_MOBILE_INVALID_ARGUMENT;
    n = strlen(json);
    data = (uint8_t *)malloc(n + 1);
    if (!data) return MEMORIA_MOBILE_INTERNAL_ERROR;
    memcpy(data, json, n + 1);
    out->data = data;
    out->size = n;
    return status;
}

static memoria_mobile_status set_responsef(memoria_mobile_buffer *out, memoria_mobile_status status, const char *fmt, ...) {
    va_list args;
    va_list measure;
    int needed;
    int written;
    uint8_t *data;
    if (!out || !fmt) return MEMORIA_MOBILE_INVALID_ARGUMENT;
    va_start(args, fmt);
    va_copy(measure, args);
    needed = vsnprintf(NULL, 0, fmt, measure);
    va_end(measure);
    if (needed < 0) {
        va_end(args);
        return MEMORIA_MOBILE_INTERNAL_ERROR;
    }
    data = (uint8_t *)malloc((size_t)needed + 1u);
    if (!data) {
        va_end(args);
        return MEMORIA_MOBILE_INTERNAL_ERROR;
    }
    written = vsnprintf((char *)data, (size_t)needed + 1u, fmt, args);
    va_end(args);
    if (written != needed) {
        free(data);
        return MEMORIA_MOBILE_INTERNAL_ERROR;
    }
    out->data = data;
    out->size = (size_t)needed;
    return status;
}

typedef struct mobile_response_builder {
    char *data;
    size_t size;
    size_t capacity;
} mobile_response_builder;

static int mobile_response_appendf(mobile_response_builder *builder, const char *fmt, ...) {
    va_list args;
    va_list measure;
    int needed;
    int written;
    size_t required;
    char *grown;
    size_t capacity;
    if (!builder || !fmt) return 0;
    va_start(args, fmt);
    va_copy(measure, args);
    needed = vsnprintf(NULL, 0, fmt, measure);
    va_end(measure);
    if (needed < 0) {
        va_end(args);
        return 0;
    }
    required = builder->size + (size_t)needed + 1u;
    if (required > builder->capacity) {
        capacity = builder->capacity ? builder->capacity : 512u;
        while (capacity < required) {
            if (capacity > ((size_t)-1) / 2u) {
                va_end(args);
                return 0;
            }
            capacity *= 2u;
        }
        grown = (char *)realloc(builder->data, capacity);
        if (!grown) {
            va_end(args);
            return 0;
        }
        builder->data = grown;
        builder->capacity = capacity;
    }
    written = vsnprintf(
        builder->data + builder->size,
        builder->capacity - builder->size,
        fmt,
        args
    );
    va_end(args);
    if (written != needed) return 0;
    builder->size += (size_t)written;
    return 1;
}

static memoria_mobile_status unresolved(memoria_mobile_buffer *out, const char *reason) {
    char *e = json_escape(reason);
    char buf[512];
    if (!e) return MEMORIA_MOBILE_INTERNAL_ERROR;
    snprintf(buf, sizeof(buf), "{\"status\":\"UNRESOLVED\",\"reason\":\"%s\"}", e);
    free(e);
    return set_response(out, buf, MEMORIA_MOBILE_UNRESOLVED);
}

static int starts_word_ci(const char *s, const char *word) {
    size_t i = 0, j = 0;
    if (!s || !word) return 0;
    while (s[i] && isspace((unsigned char)s[i])) ++i;
    while (word[j]) {
        if (!s[i + j]) return 0;
        if (tolower((unsigned char)s[i + j]) != tolower((unsigned char)word[j])) return 0;
        ++j;
    }
    return s[i + j] == 0 || !isalnum((unsigned char)s[i + j]);
}

static int looks_like_question_text(const char *text) {
    static const char *question_starts[] = {
        "qual", "quais", "quem", "onde", "quando", "como", "quanto", "quantos", "quantas",
        "por que", "porque", "what", "which", "who", "where", "when", "how", "why",
        "can", "could", "would", "should", "do", "does", "did"
    };
    size_t i;
    if (!text) return 0;
    if (strchr(text, '?')) return 1;
    for (i = 0; i < sizeof(question_starts)/sizeof(question_starts[0]); ++i)
        if (starts_word_ci(text, question_starts[i])) return 1;
    return 0;
}

static int contains_ci(const char *text, const char *needle) {
    const char *p;
    if (!text || !needle || !*needle) return 0;
    for (p = text; *p; ++p) {
        const char *a = p;
        const char *b = needle;
        while (*a && *b && tolower((unsigned char)*a) == tolower((unsigned char)*b)) { ++a; ++b; }
        if (!*b) return 1;
    }
    return 0;
}

static int temporal_word_byte(unsigned char c) {
    return isalnum(c) || c >= 0x80 || c == '_' || c == '-';
}

static int contains_word_ci(const char *text, const char *word) {
    size_t length = strlen(word);
    for (const char *p = text; *p; ++p) {
        if ((p == text || !temporal_word_byte((unsigned char)p[-1])) &&
            strncasecmp(p, word, length) == 0 &&
            !temporal_word_byte((unsigned char)p[length])) return 1;
    }
    return 0;
}

static int temporal_query_flags(const char *query, int *wants_previous, int *wants_current) {
    static const char *previous_words[] = {"before", "previous", "prior", "earlier", "old", "antes", "anterior", "antigo", "era", "anteriormente"};
    static const char *current_words[] = {"now", "current", "latest", "present", "agora", "atual", "ultimo", "atualmente"};
    size_t i;
    int p = 0, c = 0;
    if (!query) return 0;
    for (i = 0; i < sizeof(previous_words)/sizeof(previous_words[0]); ++i) if (contains_word_ci(query, previous_words[i])) { p = 1; break; }
    for (i = 0; i < sizeof(current_words)/sizeof(current_words[0]); ++i) if (contains_word_ci(query, current_words[i])) { c = 1; break; }
    if (wants_previous) *wants_previous = p;
    if (wants_current) *wants_current = c;
    return p || c;
}

static int temporal_turn_eligible(const turn_row *turn) {
    if (!turn || !turn->memory_id || !turn->text || turn->relation_count == 0) return 0;
    if (turn->authority < 0.5) return 0;
    if (turn->source_type && strcmp(turn->source_type, "user_query") == 0) return 0;
    if (turn->source_type && strcmp(turn->source_type, "user_assertion") == 0 && looks_like_question_text(turn->text)) return 0;
    return 1;
}

static turn_row *find_turn(memoria_mobile_handle *h, const char *memory_id) {
    size_t i;
    if (!h || !memory_id) return NULL;
    for (i = 0; i < h->turn_count; ++i) if (h->turns[i].memory_id && strcmp(h->turns[i].memory_id, memory_id) == 0) return &h->turns[i];
    return NULL;
}

static int turn_namespace_matches(const turn_row *turn, const char *namespace_id) {
    const char *stored = turn && turn->namespace_id ? turn->namespace_id : "";
    const char *requested = namespace_id ? namespace_id : "";
    return strcmp(stored, requested) == 0;
}

static turn_row *find_turn_in_namespace(memoria_mobile_handle *h, const char *memory_id, const char *namespace_id) {
    size_t i;
    if (!h || !memory_id) return NULL;
    for (i = 0; i < h->turn_count; ++i)
        if (h->turns[i].memory_id && strcmp(h->turns[i].memory_id, memory_id) == 0 &&
            turn_namespace_matches(&h->turns[i], namespace_id)) return &h->turns[i];
    return NULL;
}

typedef struct lineage_root {
    const char *memory_id;
    const char *source_type;
    double authority;
    long order;
    const char *created_time;
} lineage_root;

typedef struct memory_ref {
    turn_row *turn;
    int relation_index;
} memory_ref;

static uint64_t memory_key_hash(const char *namespace_id, const char *memory_id) {
    const unsigned char *p;
    uint64_t hash = UINT64_C(14695981039346656037);
    const char *ns = namespace_id ? namespace_id : "";
    if (!memory_id) return 0;
    for (p = (const unsigned char *)ns; *p; ++p) { hash ^= (uint64_t)*p; hash *= UINT64_C(1099511628211); }
    hash ^= UINT64_C(255); hash *= UINT64_C(1099511628211);
    for (p = (const unsigned char *)memory_id; *p; ++p) { hash ^= (uint64_t)*p; hash *= UINT64_C(1099511628211); }
    return hash ? hash : UINT64_C(1);
}

static const char *memory_index_slot_id(memoria_mobile_handle *h, const memory_index_slot *slot) {
    turn_row *turn;
    if (!h || !slot || !slot->occupied || slot->turn_index >= h->turn_count) return NULL;
    turn = &h->turns[slot->turn_index];
    if (slot->relation_index < 0) return turn->memory_id;
    if ((size_t)slot->relation_index >= turn->relation_count) return NULL;
    return turn->relation_memory_ids[slot->relation_index];
}

static int memory_index_slot_matches(
    memoria_mobile_handle *h,
    const memory_index_slot *slot,
    uint64_t hash,
    const char *memory_id,
    const char *namespace_id
) {
    const char *stored_id;
    turn_row *turn;
    if (!h || !slot || !slot->occupied || slot->hash != hash || slot->turn_index >= h->turn_count) return 0;
    turn = &h->turns[slot->turn_index];
    if (!turn_namespace_matches(turn, namespace_id)) return 0;
    stored_id = memory_index_slot_id(h, slot);
    return stored_id && strcmp(stored_id, memory_id) == 0;
}

static int memory_index_rehash(memoria_mobile_handle *h, size_t new_capacity) {
    memory_index_slot *slots;
    size_t i;
    if (!h || new_capacity < INITIAL_MEMORY_INDEX_CAPACITY || (new_capacity & (new_capacity - 1u)) != 0) return 0;
    if (new_capacity > ((size_t)-1) / sizeof(*slots)) return 0;
    slots = (memory_index_slot *)calloc(new_capacity, sizeof(*slots));
    if (!slots) return 0;
    for (i = 0; i < h->memory_index_capacity; ++i) {
        memory_index_slot current = h->memory_index[i];
        size_t pos;
        if (!current.occupied) continue;
        pos = (size_t)(current.hash & (uint64_t)(new_capacity - 1u));
        while (slots[pos].occupied) pos = (pos + 1u) & (new_capacity - 1u);
        slots[pos] = current;
    }
    free(h->memory_index);
    h->memory_index = slots;
    h->memory_index_capacity = new_capacity;
    return 1;
}

static int memory_index_reserve(memoria_mobile_handle *h, size_t desired_count) {
    size_t capacity;
    if (!h) return 0;
    capacity = h->memory_index_capacity ? h->memory_index_capacity : INITIAL_MEMORY_INDEX_CAPACITY;
    while (desired_count > (capacity * 7u) / 10u) {
        if (capacity > ((size_t)-1) / 2u) return 0;
        capacity *= 2u;
    }
    if (capacity == h->memory_index_capacity) return 1;
    return memory_index_rehash(h, capacity);
}

static int memory_index_insert_prepared(
    memoria_mobile_handle *h,
    size_t turn_index,
    int relation_index,
    const char *memory_id,
    const char *namespace_id
) {
    uint64_t hash;
    size_t pos, probes = 0;
    if (!h || !memory_id || !*memory_id || !h->memory_index_capacity || turn_index >= h->turn_count) return 0;
    hash = memory_key_hash(namespace_id, memory_id);
    pos = (size_t)(hash & (uint64_t)(h->memory_index_capacity - 1u));
    while (probes++ < h->memory_index_capacity) {
        memory_index_slot *slot = &h->memory_index[pos];
        if (!slot->occupied) {
            slot->hash = hash;
            slot->turn_index = turn_index;
            slot->relation_index = relation_index;
            slot->occupied = 1;
            ++h->memory_index_count;
            return 1;
        }
        if (memory_index_slot_matches(h, slot, hash, memory_id, namespace_id)) return 1;
        pos = (pos + 1u) & (h->memory_index_capacity - 1u);
    }
    return 0;
}

static int memory_index_rebuild(memoria_mobile_handle *h) {
    size_t i, j, desired = 0;
    if (!h) return 0;
    free(h->memory_index);
    h->memory_index = NULL;
    h->memory_index_capacity = 0;
    h->memory_index_count = 0;
    for (i = 0; i < h->turn_count; ++i) desired += 1u + h->turns[i].relation_count;
    if (!memory_index_reserve(h, desired)) return 0;
    for (i = 0; i < h->turn_count; ++i) {
        turn_row *turn = &h->turns[i];
        if (!memory_index_insert_prepared(h, i, -1, turn->memory_id, turn->namespace_id)) return 0;
        for (j = 0; j < turn->relation_count; ++j)
            if (turn->relation_memory_ids[j][0] &&
                !memory_index_insert_prepared(h, i, (int)j, turn->relation_memory_ids[j], turn->namespace_id)) return 0;
    }
    return 1;
}

static int find_memory_ref_linear(memoria_mobile_handle *h, const char *memory_id, const char *namespace_id, memory_ref *out) {
    size_t i, j;
    if (!h || !memory_id || !out) return 0;
    for (i = 0; i < h->turn_count; ++i) {
        turn_row *turn = &h->turns[i];
        if (!turn_namespace_matches(turn, namespace_id)) continue;
        if (turn->memory_id && strcmp(turn->memory_id, memory_id) == 0) {
            out->turn = turn; out->relation_index = -1; return 1;
        }
        for (j = 0; j < turn->relation_count; ++j) if (turn->relation_memory_ids[j][0] && strcmp(turn->relation_memory_ids[j], memory_id) == 0) {
            out->turn = turn; out->relation_index = (int)j; return 1;
        }
    }
    return 0;
}

static int find_memory_ref(memoria_mobile_handle *h, const char *memory_id, const char *namespace_id, memory_ref *out) {
    uint64_t hash;
    size_t pos, probes = 0;
    if (!h || !memory_id || !out) return 0;
    if (!h->memory_index_capacity) return find_memory_ref_linear(h, memory_id, namespace_id, out);
    hash = memory_key_hash(namespace_id, memory_id);
    pos = (size_t)(hash & (uint64_t)(h->memory_index_capacity - 1u));
    while (probes++ < h->memory_index_capacity) {
        memory_index_slot *slot = &h->memory_index[pos];
        if (!slot->occupied) return 0;
        if (memory_index_slot_matches(h, slot, hash, memory_id, namespace_id)) {
            out->turn = &h->turns[slot->turn_index];
            out->relation_index = slot->relation_index;
            return 1;
        }
        pos = (pos + 1u) & (h->memory_index_capacity - 1u);
    }
    return 0;
}

static int traceable_source_type(const char *source_type) {
    return source_type && (
        strcmp(source_type,"derived_relation") == 0 ||
        strcmp(source_type,"retrieved_replay") == 0 ||
        strcmp(source_type,"assistant_generated") == 0
    );
}

static int better_root(const lineage_root *candidate, const lineage_root *best, int found) {
    if (!found) return 1;
    if (candidate->authority > best->authority + 1e-12) return 1;
    if (candidate->authority < best->authority - 1e-12) return 0;
    if (candidate->order > best->order) return 1;
    if (candidate->order < best->order) return 0;
    return strcmp(candidate->memory_id,best->memory_id) < 0;
}

static int active_lineage_root(memoria_mobile_handle *h, const char *memory_id, const char *namespace_id, lineage_root *out) {
    memoria_lineage_result result = {0};
    turn_row *root;
    if (!h || !memory_id || !*memory_id || !out) return 0;
    if (!memoria_lineage_rows_resolve(h->turns, h->turn_count, memory_id, namespace_id, &result)) return 0;
    if (!result.factual_active || !result.representative_root_id) return 0;
    root = find_turn_in_namespace(h, result.representative_root_id, namespace_id);
    if (!root || root->superseded || root->superseded_by[0]) return 0;
    out->memory_id = root->memory_id;
    out->source_type = root->source_type;
    out->authority = root->authority;
    out->order = root->order;
    out->created_time = root->created_time;
    return 1;
}

static int turn_relations_to_json(const turn_row *turn, char *out, size_t out_size) {
    const char *ids[MAX_RELATIONS_PER_TURN];
    size_t i;
    if (!turn) return 0;
    for (i = 0; i < turn->relation_count; ++i) ids[i] = turn->relation_memory_ids[i];
    return memoria_relations_to_json_with_ids(
        turn->relations, ids, turn->relation_count, turn->memory_id, out, out_size
    );
}

static int turn_factual_active(memoria_mobile_handle *h, const turn_row *turn) {
    lineage_root root;
    if (!h || !turn || !turn->memory_id) return 0;
    return active_lineage_root(h, turn->memory_id, turn->namespace_id, &root);
}

static int same_relation_key(const memoria_relation *a, const memoria_relation *b) {
    if (!a || !b) return 0;
    return strcasecmp(a->subject, b->subject) == 0 && strcasecmp(a->predicate, b->predicate) == 0;
}

static int temporal_target_from_query(memoria_mobile_handle *h, const char *query, const char *namespace_id, const memoria_relation **target) {
    size_t i, j;
    const memoria_relation *found = NULL;
    if (!h || !query || !target) return 0;
    for (i = 0; i < h->turn_count; ++i) {
        turn_row *turn = &h->turns[i];
        if (!turn_namespace_matches(turn, namespace_id) || !temporal_turn_eligible(turn)) continue;
        for (j = 0; j < turn->relation_count; ++j) {
            const memoria_relation *rel = &turn->relations[j];
            if (!rel->subject[0] || !rel->predicate[0] || !contains_ci(query, rel->subject)) continue;
            if (!found) found = rel;
            else if (!same_relation_key(found, rel)) return -1;
        }
    }
    *target = found;
    return found ? 1 : 0;
}

/* Typed questions select a property before looking for an entity mention. */
static const char *temporal_requested_property(const char *query, const char **entity_query,
                                                int *requires_typed_history) {
    static const struct {
        const char *cue;
        const char *property;
        int requires_typed_history;
    } cues[] = {
        {"cor", "color", 0}, {"tensao", "voltage", 0}, {"volts", "voltage", 0},
        {"a que horas", "departure_time", 0}, {"horario de partida", "departure_time", 0},
        {"horario de saida", "departure_time", 0}, {"onde", "location", 0},
        {"quanto pesa", "weight", 1}, {"quanto pesava", "weight", 1}, {"peso", "weight", 1},
        {"a quem pertence", "owner", 1}, {"a quem pertencia", "owner", 1},
        {"dono", "owner", 1}, {"dona", "owner", 1}, {"proprietario", "owner", 1},
        {"proprietaria", "owner", 1},
        {"quem dirige", "driver", 1}, {"quem dirigia", "driver", 1},
        {"motorista", "driver", 1},
    };
    for (const char *p = query; *p; ++p) {
        if (p != query && p[-1] != ' ') continue;
        for (size_t i = 0; i < sizeof(cues) / sizeof(cues[0]); ++i) {
            const size_t length = strlen(cues[i].cue);
            if (strncmp(p, cues[i].cue, length) == 0 && (p[length] == 0 || p[length] == ' ')) {
                *entity_query = p + length;
                *requires_typed_history = cues[i].requires_typed_history;
                return cues[i].property;
            }
        }
    }
    return NULL;
}

static memoria_mobile_status typed_temporal_unresolved(memoria_mobile_buffer *out, const char *reason) {
    return set_responsef(out, MEMORIA_MOBILE_UNRESOLVED,
                         "{\"status\":\"UNRESOLVED\",\"temporal_state_used\":true,\"reason\":\"%s\"}",
                         reason);
}

static const char *transition_entity_name(const char *entity) {
    static const char *prefixes[] = {"na ", "no ", "da ", "do ", "em ", "com a ", "com o "};
    if (*entity != ' ') return "";
    ++entity;
    for (size_t i = 0; i < sizeof(prefixes) / sizeof(prefixes[0]); ++i) {
        size_t width = strlen(prefixes[i]);
        if (strncmp(entity, prefixes[i], width) == 0) return entity + width;
    }
    return entity;
}

static const struct {
    const char *property;
    const char *label;
} entity_transition_properties[] = {
    {"color", "cor"}, {"voltage", "tensão"}, {"departure_time", "horário de partida"},
    {"location", "localização"}, {"weight", "peso"}, {"owner", "proprietário"},
    {"driver", "motorista"},
};

typedef struct entity_transition {
    size_t property_index;
    memoria_temporal_state_result state;
    int equal_endpoints;
} entity_transition;

static size_t collect_entity_transitions(
    const char *entity, const memoria_state_fact *facts, size_t fact_count,
    int latest_only, entity_transition *out
) {
    size_t count = 0;
    for (size_t i = 0; i < sizeof(entity_transition_properties) / sizeof(entity_transition_properties[0]); ++i) {
        memoria_temporal_state_result state = memoria_temporal_state_resolve(
            entity, entity_transition_properties[i].property, facts, fact_count
        );
        if (!state.transition_detected) continue;
        if (latest_only && count) {
            long newest_order = out[0].state.transition_order;
            if (state.transition_order < newest_order) continue;
            if (state.transition_order > newest_order) count = 0;
        }
        out[count++] = (entity_transition){.property_index = i, .state = state};
    }
    return count;
}

typedef struct temporal_order_range {
    long from;
    long to;
} temporal_order_range;

typedef struct timeline_conflict {
    const memoria_state_fact *facts;
    size_t count;
    const memoria_state_fact *resume;
    int at_from_endpoint;
    int at_to_endpoint;
} timeline_conflict;

typedef struct timeline_conflicts {
    timeline_conflict *items;
    size_t count;
    int chronological;
} timeline_conflicts;

static int compare_event_facts(const void *left, const void *right) {
    const memoria_state_fact *a = left, *b = right;
    if (a->order != b->order) return a->order < b->order ? -1 : 1;
    int property = strcmp(a->property, b->property);
    return property ? property : strcmp(a->memory_id, b->memory_id);
}

/* The kernel reports an indeterminate state when the latest readings clash.
 * Locate that property group within the order-sorted endpoint history. */
static timeline_conflict endpoint_conflict(
    const char *property, const memoria_state_fact *facts, size_t count
) {
    while (count && strcmp(property, facts[count - 1].property) != 0) --count;
    if (!count) return (timeline_conflict){0};
    const long order = facts[count - 1].order;
    size_t first = count - 1;
    while (first && facts[first - 1].order == order &&
           strcmp(property, facts[first - 1].property) == 0) --first;
    if (count - first < 2) return (timeline_conflict){0};
    return (timeline_conflict){.facts = facts + first, .count = count - first};
}

static size_t compare_entity_states(
    const char *entity, memoria_state_fact *facts, size_t count,
    long from_order, entity_transition *out, timeline_conflicts *conflicts
) {
    size_t earlier_count = 0, changes = 0;
    qsort(facts, count, sizeof(*facts), compare_event_facts);
    while (earlier_count < count && facts[earlier_count].order <= from_order) ++earlier_count;
    for (size_t i = 0; i < sizeof(entity_transition_properties) / sizeof(entity_transition_properties[0]); ++i) {
        const char *property = entity_transition_properties[i].property;
        memoria_temporal_state_result before =
            memoria_temporal_state_resolve(entity, property, facts, earlier_count);
        memoria_temporal_state_result after =
            memoria_temporal_state_resolve(entity, property, facts, count);
        if (!before.hit || !after.hit) {
            timeline_conflict initial = before.hit ? (timeline_conflict){0}
                : endpoint_conflict(property, facts, earlier_count);
            timeline_conflict final = after.hit ? (timeline_conflict){0}
                : endpoint_conflict(property, facts, count);
            if (initial.facts) {
                initial.at_from_endpoint = 1;
                initial.at_to_endpoint = initial.facts == final.facts;
                conflicts->items[conflicts->count++] = initial;
            }
            if (final.facts && final.facts != initial.facts) {
                final.at_to_endpoint = 1;
                conflicts->items[conflicts->count++] = final;
            }
            continue;
        }
        /* A second observation is needed to corroborate equality. Carrying
         * a single old reading through both endpoints is not corroboration. */
        if (before.current_order == after.current_order) continue;
        out[changes++] = (entity_transition){
            .property_index = i,
            .state = {
                .previous_memory_id = before.current_memory_id,
                .current_memory_id = after.current_memory_id,
                .previous_value = before.current_value,
                .previous_order = before.current_order,
                .confidence = before.confidence < after.confidence ? before.confidence : after.confidence,
            },
            .equal_endpoints = strcasecmp(before.current_value, after.current_value) == 0,
        };
    }
    return changes;
}

static int compare_timeline_facts(const void *left, const void *right) {
    const memoria_state_fact *a = left, *b = right;
    int property = strcmp(a->property, b->property);
    if (property) return property;
    if (a->order != b->order) return a->order < b->order ? -1 : 1;
    return strcmp(a->memory_id, b->memory_id);
}

static int compare_timeline_changes(const void *left, const void *right) {
    const entity_transition *a = left, *b = right;
    if (a->state.transition_order != b->state.transition_order)
        return a->state.transition_order < b->state.transition_order ? -1 : 1;
    return (a->property_index > b->property_index) - (a->property_index < b->property_index);
}

static int compare_timeline_conflicts(const void *left, const void *right) {
    const timeline_conflict *a = left, *b = right;
    if (a->facts->order != b->facts->order) return a->facts->order < b->facts->order ? -1 : 1;
    return strcmp(a->facts->property, b->facts->property);
}

static size_t collect_timeline_changes(
    memoria_state_fact *facts, size_t count, long from_order, entity_transition *out,
    timeline_conflicts *conflicts
) {
    size_t changes = 0;
    qsort(facts, count, sizeof(*facts), compare_timeline_facts);
    for (size_t i = 0; i < sizeof(entity_transition_properties) / sizeof(entity_transition_properties[0]); ++i) {
        const char *property = entity_transition_properties[i].property;
        const memoria_state_fact *previous = NULL;
        timeline_conflict prior_conflict = {0};
        size_t unrecovered = conflicts->count;
        for (size_t j = 0; j < count;) {
            const size_t start = j;
            const memoria_state_fact *fact = &facts[j++];
            if (strcmp(fact->property, property) != 0) continue;
            int conflict = 0;
            while (j < count && facts[j].order == fact->order && strcmp(facts[j].property, property) == 0) {
                if (strcasecmp(fact->value, facts[j].value) != 0) conflict = 1;
                ++j;
            }
            const timeline_conflict group = {.facts = fact, .count = j - start};
            if (fact->order < from_order) {
                prior_conflict = conflict ? group : (timeline_conflict){0};
            } else {
                if (prior_conflict.facts && fact->order > from_order)
                    conflicts->items[conflicts->count++] = prior_conflict;
                prior_conflict = (timeline_conflict){0};
                if (conflict) {
                    conflicts->items[conflicts->count++] = group;
                } else {
                    for (; unrecovered < conflicts->count; ++unrecovered)
                        conflicts->items[unrecovered].resume = fact;
                }
            }
            /* Conflicting readings cannot support a transition across the gap. */
            if (conflict) {
                previous = NULL;
                continue;
            }
            if (fact->order > from_order && previous && strcasecmp(previous->value, fact->value) != 0) {
                out[changes++] = (entity_transition){.property_index = i, .state = {
                    .previous_memory_id = previous->memory_id,
                    .current_memory_id = fact->memory_id,
                    .previous_value = previous->value,
                    .previous_order = previous->order,
                    .confidence = previous->authority < fact->authority ? previous->authority : fact->authority,
                    .transition_order = fact->order,
                }};
            }
            previous = fact;
        }
        if (prior_conflict.facts) conflicts->items[conflicts->count++] = prior_conflict;
    }
    qsort(out, changes, sizeof(*out), compare_timeline_changes);
    qsort(conflicts->items, conflicts->count, sizeof(*conflicts->items), compare_timeline_conflicts);
    return changes;
}

static int append_transition_provenance(
    mobile_response_builder *builder, const char *separator, const char *id, const turn_row *turn
) {
    char *type = json_escape(turn->source_type);
    char *root = json_escape(turn->ultimate_source_memory_id);
    char *time = json_escape(turn->created_time);
    int written = type && root && time && mobile_response_appendf(builder,
        "%s{\"memory_id\":\"%s\",\"source_type\":\"%s\",\"source_authority\":%.6f,"
        "\"ultimate_source_memory_id\":\"%s\",\"created_order\":%ld,\"created_time\":\"%s\"}",
        separator, id, type, turn->authority, root, turn->order, time);
    free(type);
    free(root);
    free(time);
    return written;
}

static memoria_mobile_status render_entity_transitions(
    memoria_mobile_handle *h, const char *namespace_id, const entity_transition *transitions,
    size_t count, int latest_only, const temporal_order_range *range, const timeline_conflicts *conflicts,
    memoria_mobile_status result_status, memoria_mobile_buffer *out
) {
    const int timeline = conflicts && conflicts->chronological;
    mobile_response_builder ids = {0}, context = {0}, provenance = {0}, changes = {0}, relations = {0};
    mobile_response_builder conflict_json = {0}, equal_endpoints = {0};
    double confidence = 1.0;
    memoria_mobile_status status = MEMORIA_MOBILE_INTERNAL_ERROR;

    for (size_t i = 0; i < count; ++i) {
        const entity_transition *transition = &transitions[i];
        const memoria_temporal_state_result *state = &transition->state;
        memory_ref before_ref, after_ref;
        const char *after_id_raw = latest_only ? state->transition_memory_id : state->current_memory_id;
        if (!find_memory_ref(h, state->previous_memory_id, namespace_id, &before_ref) ||
            !find_memory_ref(h, after_id_raw, namespace_id, &after_ref) ||
            before_ref.relation_index >= 0 || after_ref.relation_index >= 0) goto done;
        const turn_row *before = before_ref.turn, *after = after_ref.turn;
        const char *property = entity_transition_properties[transition->property_index].property;
        const char *label = entity_transition_properties[transition->property_index].label;

        memoria_relation latest_relation = {0};
        char relation_json[1024];
        if (!memoria_extract_attribute_relation(after->text, &latest_relation) ||
            !memoria_relations_to_json(&latest_relation, 1, after->memory_id, relation_json, sizeof(relation_json)))
            goto done;

        char *before_id = json_escape(before->memory_id), *after_id = json_escape(after->memory_id);
        char *before_text = json_escape(before->text), *after_text = json_escape(after->text);
        char *before_value = json_escape(state->previous_value), *after_value = json_escape(latest_relation.object);
        const char *comma = i ? "," : "";
        mobile_response_builder *difference = transition->equal_endpoints ? &equal_endpoints : &changes;
        int written = before_id && after_id && before_text && after_text && before_value && after_value &&
            mobile_response_appendf(&ids, "%s\"%s\",\"%s\"", comma, before_id, after_id) &&
            (range
                ? mobile_response_appendf(&context, "%s%s: %s\\nORDEM %ld: %s\\nORDEM %ld: %s",
                                          i ? "\\n\\n" : "",
                                          transition->equal_endpoints ? "MESMO VALOR NOS DOIS PONTOS" : "TRANSITION",
                                          label, timeline ? before->order : range->from, before_text,
                                          timeline ? after->order : range->to, after_text)
                : mobile_response_appendf(&context, "%sTRANSITION: %s\\nPREVIOUS: %s\\nCURRENT: %s",
                                          i ? "\\n\\n" : "", label, before_text, after_text)) &&
            append_transition_provenance(&provenance, comma, before_id, before) &&
            append_transition_provenance(&provenance, ",", after_id, after) &&
            mobile_response_appendf(difference,
                "%s{\"property\":\"%s\",\"previous_value\":\"%s\",\"current_value\":\"%s\","
                "\"previous_memory_id\":\"%s\",\"current_memory_id\":\"%s\","
                "\"previous_order\":%ld,\"current_order\":%ld",
                difference->size ? "," : "", property, before_value, after_value, before_id, after_id,
                state->previous_order, after->order) &&
            (!range || mobile_response_appendf(difference, ",\"from_order\":%ld,\"to_order\":%ld",
                                               range->from, range->to)) &&
            ((range && !timeline) || mobile_response_appendf(difference, ",\"transition_order\":%ld",
                                                             state->transition_order)) &&
            mobile_response_appendf(difference, "}") &&
            (transition->equal_endpoints ||
             mobile_response_appendf(&relations, "%s%.*s", relations.size ? "," : "",
                                     (int)strlen(relation_json) - 2, relation_json + 1));
        free(before_id); free(after_id); free(before_text); free(after_text);
        free(before_value); free(after_value);
        if (!written) goto done;
        if (state->confidence < confidence) confidence = state->confidence;
        if (after->authority < confidence) confidence = after->authority;
    }

    for (size_t i = 0; conflicts && i < conflicts->count; ++i) {
        const timeline_conflict *conflict = &conflicts->items[i];
        const memoria_state_fact *first = conflict->facts;
        if (!mobile_response_appendf(&conflict_json,
            "%s{\"property\":\"%s\",\"order\":%ld,\"from_order\":%ld,\"to_order\":%ld,"
            "\"inherited\":%s",
            i ? "," : "", first->property, first->order, range->from, range->to,
            first->order < range->from ? "true" : "false") ||
            !mobile_response_appendf(&context, "%sCONFLITO na ordem %ld", context.size ? "\\n\\n" : "", first->order))
            goto done;
        if (conflict->at_from_endpoint || conflict->at_to_endpoint) {
            long endpoint = conflict->at_from_endpoint ? range->from : range->to;
            if (!mobile_response_appendf(&conflict_json, ",\"endpoint_orders\":[%ld", endpoint) ||
                !mobile_response_appendf(&context, "\\nConflito no ponto %ld da comparação", endpoint))
                goto done;
            if (conflict->at_from_endpoint && conflict->at_to_endpoint &&
                (!mobile_response_appendf(&conflict_json, ",%ld", range->to) ||
                 !mobile_response_appendf(&context, " e no ponto %ld", range->to))) goto done;
            if (!mobile_response_appendf(&conflict_json, "]")) goto done;
        }
        if (!mobile_response_appendf(&conflict_json, ",\"observations\":[")) goto done;
        for (size_t j = 0; j < conflict->count; ++j) {
            const memoria_state_fact *fact = &conflict->facts[j];
            memory_ref source;
            if (!find_memory_ref(h, fact->memory_id, namespace_id, &source) || source.relation_index >= 0)
                goto done;
            char *id = json_escape(fact->memory_id);
            char *value = json_escape(fact->value);
            char *text = json_escape(source.turn->text);
            int written = id && value && text &&
                mobile_response_appendf(&conflict_json, "%s{\"memory_id\":\"%s\",\"value\":\"%s\"}",
                                        j ? "," : "", id, value) &&
                mobile_response_appendf(&context, "\\n%s", text) &&
                mobile_response_appendf(&ids, "%s\"%s\"", ids.size ? "," : "", id) &&
                append_transition_provenance(&provenance, provenance.size ? "," : "", id, source.turn);
            free(id); free(value); free(text);
            if (!written) goto done;
            if (fact->authority < confidence) confidence = fact->authority;
        }
        if (conflict->resume) {
            const memoria_state_fact *resume = conflict->resume;
            memory_ref source;
            if (!find_memory_ref(h, resume->memory_id, namespace_id, &source) || source.relation_index >= 0)
                goto done;
            char *id = json_escape(resume->memory_id);
            char *value = json_escape(resume->value);
            char *text = json_escape(source.turn->text);
            int written = id && value && text &&
                mobile_response_appendf(&conflict_json,
                    "],\"resume\":{\"memory_id\":\"%s\",\"value\":\"%s\",\"order\":%ld}}",
                    id, value, resume->order) &&
                mobile_response_appendf(&context, "\\nESTADO RETOMADO na ordem %ld: %s", resume->order, text) &&
                mobile_response_appendf(&ids, ",\"%s\"", id) &&
                append_transition_provenance(&provenance, ",", id, source.turn);
            free(id); free(value); free(text);
            if (!written) goto done;
            if (resume->authority < confidence) confidence = resume->authority;
        } else if (!mobile_response_appendf(&conflict_json, "],\"resume\":null}")) {
            goto done;
        }
    }

    char cutoff_json[64] = "";
    if (result_status == MEMORIA_MOBILE_UNRESOLVED && range && range->from == range->to)
        snprintf(cutoff_json, sizeof(cutoff_json), ",\"as_of_order\":%ld", range->to);
    status = set_responsef(out, result_status,
        "{\"status\":\"%s\",\"confidence\":%.6f,\"memory_ids\":[%s],\"selected_context\":\"%s\","
        "\"relations\":[%s],\"provenance\":[%s],\"temporal_state_used\":true,"
        "\"transition_detected\":%s,\"temporal_changes\":[%s],\"temporal_conflicts\":[%s],"
        "\"temporal_equal_endpoints\":[%s]%s}",
        result_status == MEMORIA_MOBILE_OK ? "HIT" : "UNRESOLVED",
        result_status == MEMORIA_MOBILE_OK ? confidence : 0.0,
        ids.data, context.data, relations.data ? relations.data : "", provenance.data,
        changes.size ? "true" : "false", changes.data ? changes.data : "",
        conflict_json.data ? conflict_json.data : "", equal_endpoints.data ? equal_endpoints.data : "", cutoff_json);
done:
    free(ids.data); free(context.data); free(provenance.data); free(changes.data); free(relations.data);
    free(conflict_json.data);
    free(equal_endpoints.data);
    return status;
}

/* An indeterminate snapshot has one entity and property. Its newest
 * equivalent-order group contains all observations behind the conflict. */
static memoria_mobile_status render_snapshot_conflict(
    memoria_mobile_handle *h, const char *namespace_id, memoria_state_fact *facts,
    size_t count, long order, memoria_mobile_buffer *out
) {
    if (!count) return typed_temporal_unresolved(out, "no justified state at that event order");
    qsort(facts, count, sizeof(*facts), compare_timeline_facts);
    const long latest_order = facts[count - 1].order;
    size_t first = count - 1;
    while (first && facts[first - 1].order == latest_order) --first;
    if (count - first < 2) return typed_temporal_unresolved(out, "no justified state at that event order");
    timeline_conflict conflict = {.facts = facts + first, .count = count - first};
    timeline_conflicts conflicts = {.items = &conflict, .count = 1};
    temporal_order_range point = {order, order};
    return render_entity_transitions(h, namespace_id, NULL, 0, 0, &point, &conflicts,
                                     MEMORIA_MOBILE_UNRESOLVED, out);
}

static const char *parse_order_number(const char *text, long *value) {
    if (!isspace((unsigned char)*text)) return NULL;
    while (isspace((unsigned char)*text)) ++text;
    if (!isdigit((unsigned char)*text)) return NULL;
    char *end;
    errno = 0;
    *value = strtol(text, &end, 10);
    return errno == ERANGE ? NULL : end;
}

/* Inspect raw suffixes so normalization cannot turn invalid orders into valid
 * ones. Return two for a range, one for a point, and zero for ordinary queries. */
static int parse_temporal_order(const char *query, temporal_order_range *orders, size_t *length) {
    static const char *const markers[] = {"na ordem", "entre as ordens"};
    for (const char *p = query; *p; ++p) {
        if (p != query && temporal_word_byte((unsigned char)p[-1])) continue;
        for (size_t i = 0; i < sizeof(markers) / sizeof(markers[0]); ++i) {
            const size_t width = strlen(markers[i]);
            if (strncasecmp(p, markers[i], width) != 0 ||
                temporal_word_byte((unsigned char)p[width])) continue;
            const char *end = parse_order_number(p + width, i ? &orders->from : &orders->to);
            if (!end) return -1;
            if (i) {
                if (!isspace((unsigned char)*end)) return -1;
                while (isspace((unsigned char)*end)) ++end;
                if (*end != 'e' && *end != 'E') return -1;
                end = parse_order_number(end + 1, &orders->to);
                if (!end || orders->from >= orders->to) return -1;
            }
            while (isspace((unsigned char)*end)) ++end;
            if (*end == '?') ++end;
            while (isspace((unsigned char)*end)) ++end;
            if (*end) return -1;
            *length = (size_t)(p - query);
            return i ? 2 : 1;
        }
    }
    return 0;
}

static const char *snapshot_entity_name(const char *entity) {
    static const char *const verbs[] = {"fica ", "ficava ", "esta ", "estava "};
    static const char *const articles[] = {"da ", "do ", "de ", "a ", "o ", "das ", "dos "};
    while (*entity == ' ') ++entity;
    for (size_t i = 0; i < sizeof(verbs) / sizeof(verbs[0]); ++i) {
        size_t size = strlen(verbs[i]);
        if (strncmp(entity, verbs[i], size) == 0) {
            entity += size;
            break;
        }
    }
    for (size_t i = 0; i < sizeof(articles) / sizeof(articles[0]); ++i) {
        size_t size = strlen(articles[i]);
        if (strncmp(entity, articles[i], size) == 0) return entity + size;
    }
    return entity;
}

static memoria_mobile_status render_temporal_snapshot(
    const turn_row *source, long order, double confidence, memoria_mobile_buffer *out
) {
    memoria_relation relation = {0};
    char relations[1024];
    if (!source) return typed_temporal_unresolved(out, "temporal snapshot source is unavailable");
    if (!memoria_extract_attribute_relation(source->text, &relation) ||
        !memoria_relations_to_json(&relation, 1, source->memory_id, relations, sizeof(relations)))
        return MEMORIA_MOBILE_INTERNAL_ERROR;

    char *id = json_escape(source->memory_id);
    char *text = json_escape(source->text);
    mobile_response_builder provenance = {0};
    memoria_mobile_status status = MEMORIA_MOBILE_INTERNAL_ERROR;
    if (id && text && append_transition_provenance(&provenance, "", id, source)) {
        status = set_responsef(out, MEMORIA_MOBILE_OK,
            "{\"status\":\"HIT\",\"confidence\":%.6f,\"memory_ids\":[\"%s\"],"
            "\"selected_context\":\"Na ordem %ld: %s\",\"relations\":%s,"
            "\"provenance\":[%s],\"temporal_state_used\":true,\"as_of_order\":%ld}",
            confidence, id, order, text, relations, provenance.data, order);
    }
    free(id);
    free(text);
    free(provenance.data);
    return status;
}

static temporal_session *temporal_session_slot(temporal_session *sessions, size_t capacity,
                                               const char *namespace_id) {
    size_t index = (size_t)memory_key_hash(namespace_id, "") & (capacity - 1u);
    while (sessions[index].namespace_id && strcmp(sessions[index].namespace_id, namespace_id) != 0)
        index = (index + 1u) & (capacity - 1u);
    return &sessions[index];
}

static temporal_session *temporal_history_add_session(temporal_history *history, const char *namespace_id) {
    if (history->count >= history->capacity / 2u) {
        size_t capacity = history->capacity ? history->capacity * 2u : 16u;
        if (!capacity || capacity > SIZE_MAX / sizeof(*history->sessions)) return NULL;
        temporal_session *sessions = calloc(capacity, sizeof(*sessions));
        if (!sessions) return NULL;
        for (size_t i = 0; i < history->capacity; ++i) {
            temporal_session entry = history->sessions[i];
            if (entry.namespace_id) *temporal_session_slot(sessions, capacity, entry.namespace_id) = entry;
        }
        free(history->sessions);
        history->sessions = sessions;
        history->capacity = capacity;
    }
    temporal_session *session = temporal_session_slot(history->sessions, history->capacity, namespace_id);
    session->namespace_id = namespace_id;
    ++history->count;
    return session;
}

static int temporal_session_add_candidate(temporal_session *session, size_t turn_index) {
    if (session->count == session->capacity) {
        size_t capacity = session->capacity ? session->capacity * 2u : 8u;
        if (!capacity || capacity > SIZE_MAX / sizeof(*session->candidates)) return 0;
        temporal_candidate *rows = realloc(session->candidates, capacity * sizeof(*rows));
        if (!rows) return 0;
        session->candidates = rows;
        session->capacity = capacity;
    }
    session->candidates[session->count++] = (temporal_candidate){.turn_index = turn_index};
    return 1;
}

static void temporal_history_clear(temporal_history *history) {
    for (size_t i = 0; i < history->capacity; ++i) {
        free(history->sessions[i].candidates);
        free(history->sessions[i].attributes);
    }
    free(history->sessions);
    *history = (temporal_history){0};
}

/* Keep the requested session's candidates in arrival order for tie handling. */
static int temporal_history_update(memoria_mobile_handle *h, const char *namespace_id,
                                   temporal_session **out) {
    temporal_history *history = &h->temporal_history;
    temporal_session *session = history->capacity
        ? temporal_session_slot(history->sessions, history->capacity, namespace_id) : NULL;
    if (session && !session->namespace_id) session = NULL;
    size_t start = session ? session->processed_turns : 0;
    for (size_t i = start; i < h->turn_count; ++i) {
        const turn_row *turn = &h->turns[i];
        if (!turn_namespace_matches(turn, namespace_id) || !turn->source_type ||
            turn->authority < 0.5 || !turn->text ||
            (strcmp(turn->source_type, "user_assertion") != 0 &&
             strcmp(turn->source_type, "user_correction") != 0 &&
             strcmp(turn->source_type, "direct_observation") != 0 &&
             strcmp(turn->source_type, "external_import") != 0)) continue;
        /* The key is owned by the persisted turn and lives until reset or close. */
        if (!session) session = temporal_history_add_session(history, turn->namespace_id ? turn->namespace_id : "");
        if (!session) return 0;
        if (!temporal_session_add_candidate(session, i)) {
            session->processed_turns = i;
            return 0;
        }
    }
    if (session) session->processed_turns = h->turn_count;
    *out = session;
    return 1;
}

/* Complete extraction before exposing attribute pointers to the resolver.
 * A wider cutoff may include older arrivals that previous queries skipped. */
static int temporal_session_prepare(temporal_session *session, const turn_row *turns, long cutoff) {
    size_t start = 0;
    if (cutoff <= session->prepared_through) {
        start = session->prepared_count;
        cutoff = session->prepared_through;
    }
    for (size_t i = start; i < session->count; ++i) {
        temporal_candidate *candidate = &session->candidates[i];
        const turn_row *turn = &turns[candidate->turn_index];
        if (candidate->attribute_slot || turn->order > cutoff) continue;
        memoria_relation relation = {0};
        if (looks_like_question_text(turn->text) || !memoria_extract_attribute_relation(turn->text, &relation)) {
            candidate->attribute_slot = SIZE_MAX;
            continue;
        }
        if (session->attribute_count == session->attribute_capacity) {
            size_t capacity = session->attribute_capacity ? session->attribute_capacity * 2u : 8u;
            if (!capacity || capacity > SIZE_MAX / sizeof(*session->attributes)) return 0;
            memoria_relation *attributes = realloc(session->attributes, capacity * sizeof(*attributes));
            if (!attributes) return 0;
            session->attributes = attributes;
            session->attribute_capacity = capacity;
        }
        session->attributes[session->attribute_count++] = relation;
        candidate->attribute_slot = session->attribute_count;
    }
    session->prepared_through = cutoff;
    session->prepared_count = session->count;
    return 1;
}

static int typed_temporal_facts(
    memoria_mobile_handle *h,
    const char *query,
    const temporal_session *session,
    const char *property,
    const char *concept_namespace,
    const char *concept_id,
    const char *exact_entity,
    const long *as_of_order,
    memoria_relation *target,
    memoria_state_fact *facts,
    size_t *count
) {
    const memoria_concept_index *concepts = memoria_concept_runtime_index(h->concept_runtime);
    int named_entity = concept_id != NULL;
    *count = 0;
    for (size_t i = 0; session && i < session->count; ++i) {
        const temporal_candidate *candidate = &session->candidates[i];
        if (!candidate->attribute_slot || candidate->attribute_slot == SIZE_MAX) continue;
        const turn_row *turn = &h->turns[candidate->turn_index];
        if (as_of_order && turn->order > *as_of_order) continue;
        const memoria_relation *relation = &session->attributes[candidate->attribute_slot - 1u];
        if (concept_id) {
            memoria_concept_resolution source =
                memoria_concept_resolve(concepts, concept_namespace, relation->subject);
            if (source.status != MEMORIA_CONCEPT_HIT || strcmp(source.concept_id, concept_id) != 0)
                continue;
        } else if (exact_entity) {
            char subject[MEMORIA_CONCEPT_SURFACE_CAP];
            if (memoria_concept_normalize(relation->subject, subject, sizeof(subject)) != MEMORIA_CONCEPT_OK ||
                strcmp(exact_entity, subject) != 0) continue;
        } else if (!contains_word_ci(query, relation->subject)) {
            continue;
        }
        named_entity = 1;
        if (property && strcmp(relation->predicate, property) != 0) continue;
        if (*count == 0) *target = *relation;
        else if (property && !concept_id && !same_relation_key(target, relation)) return -1;
        facts[*count] = (memoria_state_fact){
            turn->memory_id, target->subject, relation->predicate, relation->object,
            turn->order, turn->authority
        };
        ++*count;
    }
    if (*count) return 1;
    return named_entity ? -1 : 0;
}

static int try_temporal_response(
    memoria_mobile_handle *h,
    const char *query,
    const char *namespace_id,
    const char *concept_namespace,
    turn_row *fallback_turn,
    memoria_mobile_buffer *out,
    memoria_mobile_status *status_out
) {
    int wants_previous = 0, wants_current = 0;
    const memoria_relation *target = NULL;
    memoria_relation typed_target = {0};
    char normalized_query[MEMORIA_CONCEPT_QUERY_CAP];
    const char *requested_property = NULL;
    const char *entity_query = NULL;
    const char *concept_id = NULL;
    memoria_concept_resolution identity = {0};
    memoria_concept_rewrite_result mention;
    int target_state, typed = 0, requires_typed_history = 0;
    memoria_temporal_relation_source *sources = NULL;
    memoria_state_fact *facts = NULL;
    size_t source_count = 0, fact_capacity = 0, fact_count = 0, i;
    memoria_temporal_state_result state;
    turn_row *previous_turn = NULL, *current_turn = NULL;
    char relations_json[4096];
    char *prev_ctx = NULL, *curr_ctx = NULL, *entity = NULL, *property = NULL, *prev_value = NULL, *curr_value = NULL;
    char *prev_type = NULL, *prev_root = NULL, *curr_type = NULL, *curr_root = NULL;
    memoria_mobile_status response_status;

    temporal_order_range orders = {0};
    size_t cutoff_prefix_length = 0;
    const int cutoff_status = parse_temporal_order(query, &orders, &cutoff_prefix_length);
    const int compares_orders = cutoff_status == 2;
    const char *timeline_phrase = NULL;
    if (cutoff_status < 0) {
        *status_out = typed_temporal_unresolved(out, "invalid event order");
        return 1;
    }
    if (cutoff_status > 0) {
        char snapshot_query[MEMORIA_CONCEPT_QUERY_CAP];
        if (!cutoff_prefix_length || cutoff_prefix_length >= sizeof(snapshot_query)) {
            *status_out = typed_temporal_unresolved(out, "temporal entity or property is unavailable");
            return 1;
        }
        memcpy(snapshot_query, query, cutoff_prefix_length);
        snapshot_query[cutoff_prefix_length] = 0;
        if (memoria_concept_normalize(snapshot_query, normalized_query, sizeof(normalized_query)) != MEMORIA_CONCEPT_OK) {
            *status_out = typed_temporal_unresolved(out, "temporal entity or property is unavailable");
            return 1;
        }
        if (!compares_orders) {
            requested_property = temporal_requested_property(normalized_query, &entity_query, &requires_typed_history);
            if (!requested_property || !*(entity_query = snapshot_entity_name(entity_query))) {
                *status_out = typed_temporal_unresolved(out, "temporal entity or property is unavailable");
                return 1;
            }
        } else if (starts_word_ci(normalized_query, "quais mudancas ocorreram")) {
            timeline_phrase = "quais mudancas ocorreram";
        } else if (!starts_word_ci(normalized_query, "o que mudou")) {
            *status_out = typed_temporal_unresolved(out, "event range requires an entity change query");
            return 1;
        }
    }

    const char *latest_phrase = NULL;
    const int asks_what_changed = starts_word_ci(query, "o que mudou");
    const int asks_before_or_now = temporal_query_flags(query, &wants_previous, &wants_current);
    if (!cutoff_status && !asks_what_changed && !asks_before_or_now && !starts_word_ci(query, "qual")) return 0;

    const int normalized = cutoff_status ||
        memoria_concept_normalize(query, normalized_query, sizeof(normalized_query)) == MEMORIA_CONCEPT_OK;
    if (!cutoff_status && normalized) {
        if (starts_word_ci(normalized_query, "qual foi a ultima mudanca"))
            latest_phrase = "qual foi a ultima mudanca";
        else if (starts_word_ci(normalized_query, "qual a ultima mudanca"))
            latest_phrase = "qual a ultima mudanca";
    }
    const int asks_for_transition = compares_orders || (!cutoff_status && (latest_phrase || asks_what_changed));
    if (!cutoff_status && !asks_for_transition && !asks_before_or_now) return 0;
    if (asks_for_transition) {
        if (!normalized) {
            *status_out = typed_temporal_unresolved(out, "temporal entity name is unavailable");
            return 1;
        }
        const char *phrase = "o que mudou";
        if (timeline_phrase) phrase = timeline_phrase;
        if (latest_phrase) phrase = latest_phrase;
        entity_query = transition_entity_name(normalized_query + strlen(phrase));
        if (!entity_query[0]) {
            *status_out = typed_temporal_unresolved(out, "temporal entity name is unavailable");
            return 1;
        }
        wants_previous = wants_current = requires_typed_history = 1;
    } else if (!cutoff_status && !fallback_turn && normalized) {
        requested_property = temporal_requested_property(normalized_query, &entity_query,
                                                         &requires_typed_history);
    }

    if ((cutoff_status || asks_for_transition) && concept_namespace[0]) {
        identity = memoria_concept_resolve(memoria_concept_runtime_index(h->concept_runtime),
                                    concept_namespace, entity_query);
        if (identity.reason == MEMORIA_CONCEPT_REASON_AMBIGUOUS) {
            *status_out = typed_temporal_unresolved(out, "temporal entity is ambiguous in the concept catalog");
            return 1;
        }
        if (identity.status == MEMORIA_CONCEPT_HIT) concept_id = identity.concept_id;
    } else if (requested_property && concept_namespace[0]) {
        mention = memoria_concept_rewrite_query(memoria_concept_runtime_index(h->concept_runtime),
                                                concept_namespace, entity_query, 6u);
        if (mention.concept_count > 1 ||
            mention.reason == MEMORIA_CONCEPT_REWRITE_REASON_AMBIGUOUS ||
            mention.reason == MEMORIA_CONCEPT_REWRITE_REASON_AMBIGUOUS_CONTEXT) {
            *status_out = typed_temporal_unresolved(out, "temporal entity is ambiguous in the concept catalog");
            return 1;
        }
        if (mention.status != MEMORIA_CONCEPT_REWRITE_UNRESOLVED && mention.concept_count == 1)
            concept_id = mention.concept_ids[0];
    }
    if (requested_property || asks_for_transition) {
        temporal_session *session;
        if (!temporal_history_update(h, namespace_id, &session) ||
            (session && !temporal_session_prepare(session, h->turns, cutoff_status ? orders.to : LONG_MAX))) {
            *status_out = MEMORIA_MOBILE_INTERNAL_ERROR;
            return 1;
        }
        if (session && session->attribute_count) {
            facts = calloc(session->attribute_count, sizeof(*facts));
            if (!facts) {
                *status_out = MEMORIA_MOBILE_INTERNAL_ERROR;
                return 1;
            }
        }
        typed = typed_temporal_facts(h, query, session, requested_property,
                                     concept_namespace, concept_id,
                                     asks_for_transition || cutoff_status ? entity_query : NULL,
                                     cutoff_status ? &orders.to : NULL, &typed_target, facts, &fact_count);
        if (typed <= 0) {
            free(facts);
            facts = NULL;
            if (typed < 0 || requires_typed_history || cutoff_status) {
                *status_out = typed_temporal_unresolved(out, "temporal entity or requested property is not uniquely justified");
                return 1;
            }
        } else {
            target = &typed_target;
        }
    }
    if (!typed) {
        target_state = temporal_target_from_query(h, query, namespace_id, &target);
        if (target_state < 0) {
            if (status_out) *status_out = unresolved(out, "temporal state target is ambiguous");
            return 1;
        }
        if (target_state == 0 && fallback_turn) {
            if (fallback_turn->relation_count != 1) {
                if (status_out) *status_out = unresolved(out, "temporal state target is not uniquely justified");
                return 1;
            }
            target = &fallback_turn->relations[0];
        }
        if (!target) return 0;

        for (i = 0; i < h->turn_count; ++i) if (turn_namespace_matches(&h->turns[i], namespace_id) && temporal_turn_eligible(&h->turns[i])) {
            ++source_count;
            fact_capacity += h->turns[i].relation_count;
        }
        if (!source_count || !fact_capacity) {
            if (status_out) *status_out = unresolved(out, "no authoritative temporal state history");
            return 1;
        }
        sources = (memoria_temporal_relation_source *)calloc(source_count, sizeof(*sources));
        facts = (memoria_state_fact *)calloc(fact_capacity, sizeof(*facts));
        if (!sources || !facts) {
            free(sources); free(facts);
            if (status_out) *status_out = MEMORIA_MOBILE_INTERNAL_ERROR;
            return 1;
        }
        source_count = 0;
        for (i = 0; i < h->turn_count; ++i) {
            turn_row *turn = &h->turns[i];
            if (!turn_namespace_matches(turn, namespace_id) || !temporal_turn_eligible(turn)) continue;
            sources[source_count].memory_id = turn->memory_id;
            sources[source_count].relations = turn->relations;
            sources[source_count].relation_count = turn->relation_count;
            sources[source_count].order = turn->order;
            sources[source_count].authority = turn->authority;
            ++source_count;
        }
        fact_count = memoria_temporal_build_facts(sources, source_count, facts, fact_capacity);
        free(sources);
    }
    if (timeline_phrase) {
        entity_transition *transitions = calloc(fact_count, sizeof(*transitions));
        timeline_conflicts conflicts = {
            .items = calloc(fact_count, sizeof(*conflicts.items)),
            .chronological = 1,
        };
        if (transitions && conflicts.items) {
            size_t count = collect_timeline_changes(facts, fact_count, orders.from, transitions, &conflicts);
            *status_out = count || conflicts.count
                ? render_entity_transitions(h, namespace_id, transitions, count, 0, &orders, &conflicts,
                                            MEMORIA_MOBILE_OK, out)
                : typed_temporal_unresolved(out, "no justified transitions within the event range");
        } else {
            *status_out = MEMORIA_MOBILE_INTERNAL_ERROR;
        }
        free(conflicts.items);
        free(transitions);
        free(facts);
        return 1;
    }
    if (asks_for_transition) {
        entity_transition transitions[sizeof(entity_transition_properties) / sizeof(entity_transition_properties[0])];
        if (compares_orders) {
            timeline_conflict items[2 * (sizeof(transitions) / sizeof(transitions[0]))];
            timeline_conflicts conflicts = {.items = items};
            size_t count = compare_entity_states(target->subject, facts, fact_count, orders.from,
                                                 transitions, &conflicts);
            qsort(items, conflicts.count, sizeof(*items), compare_timeline_conflicts);
            *status_out = count || conflicts.count
                ? render_entity_transitions(h, namespace_id, transitions, count, 0, &orders, &conflicts,
                                            count ? MEMORIA_MOBILE_OK : MEMORIA_MOBILE_UNRESOLVED, out)
                : typed_temporal_unresolved(out, "no justified differences between the event orders");
            free(facts);
            return 1;
        }
        size_t count = collect_entity_transitions(target->subject, facts, fact_count,
                                                  latest_phrase != NULL, transitions);
        if (count && (latest_phrase || count > 1)) {
            *status_out = render_entity_transitions(h, namespace_id, transitions, count, latest_phrase != NULL,
                                                    NULL, NULL, MEMORIA_MOBILE_OK, out);
            free(facts);
            return 1;
        }
        state = (memoria_temporal_state_result){0};
        if (count == 1) {
            state = transitions[0].state;
            snprintf(typed_target.predicate, sizeof(typed_target.predicate), "%s",
                     entity_transition_properties[transitions[0].property_index].property);
        }
    } else {
        state = memoria_temporal_state_resolve(target->subject, target->predicate, facts, fact_count);
    }
    if (cutoff_status) {
        *status_out = state.hit
            ? render_temporal_snapshot(find_turn_in_namespace(h, state.current_memory_id, namespace_id),
                                       orders.to, state.confidence, out)
            : render_snapshot_conflict(h, namespace_id, facts, fact_count, orders.to, out);
        free(facts);
        return 1;
    }
    /* State values refer to cached observations or persisted turns. */
    free(facts);
    if (!state.hit) {
        if (status_out) *status_out = typed
            ? typed_temporal_unresolved(out, asks_for_transition ? "no supported transition for entity"
                                                                  : "no justified temporal state for target")
            : unresolved(out, "no justified temporal state for target");
        return 1;
    }
    if (wants_previous && !state.previous_memory_id) {
        if (status_out) *status_out = typed
            ? typed_temporal_unresolved(out, "previous temporal state is unavailable")
            : unresolved(out, "previous temporal state is unavailable");
        return 1;
    }
    current_turn = find_turn_in_namespace(h, state.current_memory_id, namespace_id);
    previous_turn = state.previous_memory_id ? find_turn_in_namespace(h, state.previous_memory_id, namespace_id) : NULL;
    if (!current_turn || (state.previous_memory_id && !previous_turn)) {
        if (status_out) *status_out = unresolved(out, "temporal source missing from native state");
        return 1;
    }
    int relations_ok;
    if (typed) {
        memoria_relation selected_relation = {0};
        const turn_row *selected_turn = wants_previous && !wants_current
            ? previous_turn : current_turn;
        if (!memoria_extract_attribute_relation(selected_turn->text, &selected_relation)) {
            *status_out = MEMORIA_MOBILE_INTERNAL_ERROR;
            return 1;
        }
        relations_ok = memoria_relations_to_json(&selected_relation, 1, selected_turn->memory_id,
                                                 relations_json, sizeof(relations_json));
    } else {
        relations_ok = turn_relations_to_json(current_turn, relations_json, sizeof(relations_json));
    }
    if (!relations_ok) {
        if (status_out) *status_out = MEMORIA_MOBILE_INTERNAL_ERROR;
        return 1;
    }

    prev_ctx = previous_turn ? json_escape(previous_turn->text) : NULL;
    curr_ctx = json_escape(current_turn->text);
    entity = json_escape(target->subject);
    property = json_escape(target->predicate);
    prev_value = state.previous_value ? json_escape(state.previous_value) : NULL;
    curr_value = json_escape(state.current_value ? state.current_value : "");
    curr_type = json_escape(current_turn->source_type ? current_turn->source_type : "");
    curr_root = json_escape(current_turn->ultimate_source_memory_id ? current_turn->ultimate_source_memory_id : "");
    if (previous_turn) {
        prev_type = json_escape(previous_turn->source_type ? previous_turn->source_type : "");
        prev_root = json_escape(previous_turn->ultimate_source_memory_id ? previous_turn->ultimate_source_memory_id : "");
    }
    if (!curr_ctx || !entity || !property || !curr_value || !curr_type || !curr_root ||
        (previous_turn && (!prev_ctx || !prev_value || !prev_type || !prev_root))) {
        free(prev_ctx); free(curr_ctx); free(entity); free(property); free(prev_value); free(curr_value);
        free(prev_type); free(prev_root); free(curr_type); free(curr_root);
        if (status_out) *status_out = MEMORIA_MOBILE_INTERNAL_ERROR;
        return 1;
    }

    if (previous_turn) {
        response_status = set_responsef(out, MEMORIA_MOBILE_OK,
            "{\"status\":\"HIT\",\"confidence\":%.6f,\"memory_ids\":[\"%s\",\"%s\"],\"selected_context\":\"PREVIOUS: %s\\nCURRENT: %s\",\"relations\":%s,\"trajectory_used\":false,\"conversation_window_count\":0,\"temporal_state_used\":true,\"entity\":\"%s\",\"property\":\"%s\",\"previous_memory_id\":\"%s\",\"current_memory_id\":\"%s\",\"previous_order\":%ld,\"current_order\":%ld,\"previous_value\":\"%s\",\"current_value\":\"%s\",\"transition_detected\":%s,\"provenance\":[{\"memory_id\":\"%s\",\"source_type\":\"%s\",\"source_authority\":%.6f,\"ultimate_source_memory_id\":\"%s\"},{\"memory_id\":\"%s\",\"source_type\":\"%s\",\"source_authority\":%.6f,\"ultimate_source_memory_id\":\"%s\"}]}",
            state.confidence, previous_turn->memory_id, current_turn->memory_id,
            prev_ctx, curr_ctx, relations_json, entity, property,
            previous_turn->memory_id, current_turn->memory_id,
            state.previous_order, state.current_order, prev_value, curr_value,
            state.transition_detected ? "true" : "false",
            previous_turn->memory_id, prev_type, previous_turn->authority, prev_root,
            current_turn->memory_id, curr_type, current_turn->authority, curr_root);
    } else {
        response_status = set_responsef(out, MEMORIA_MOBILE_OK,
            "{\"status\":\"HIT\",\"confidence\":%.6f,\"memory_ids\":[\"%s\"],\"selected_context\":\"CURRENT: %s\",\"relations\":%s,\"trajectory_used\":false,\"conversation_window_count\":0,\"temporal_state_used\":true,\"entity\":\"%s\",\"property\":\"%s\",\"previous_memory_id\":null,\"current_memory_id\":\"%s\",\"previous_order\":null,\"current_order\":%ld,\"previous_value\":null,\"current_value\":\"%s\",\"transition_detected\":false,\"provenance\":[{\"memory_id\":\"%s\",\"source_type\":\"%s\",\"source_authority\":%.6f,\"ultimate_source_memory_id\":\"%s\"}]}",
            state.confidence, current_turn->memory_id, curr_ctx, relations_json, entity, property,
            current_turn->memory_id, state.current_order, curr_value,
            current_turn->memory_id, curr_type, current_turn->authority, curr_root);
    }
    free(prev_ctx); free(curr_ctx); free(entity); free(property); free(prev_value); free(curr_value);
    free(prev_type); free(prev_root); free(curr_type); free(curr_root);
    if (status_out) *status_out = response_status;
    return 1;
}

/* These aliases describe supported language variants, without creating facts. */
static int attribute_entity_key(const char *entity, char *key, char *surface, size_t capacity) {
    static const struct {
        const char *surface;
        const char *canonical;
    } aliases[] = {
        {"bike que se dobra", "bicicleta dobravel"},
        {"bicicleta que se dobra", "bicicleta dobravel"},
        {"bike", "bicicleta"},
        {"pilha sobressalente", "bateria reserva"},
        {"bateria sobressalente", "bateria reserva"},
        {"encomenda com as", "pacote de"},
        {"encomenda com os", "pacote de"},
        {"cultivo das hortalicas", "horta"},
        {"composicao ferroviaria", "trem"},
    };
    static const char *articles[] = {"a ", "o ", "as ", "os ", "da ", "do ", "dos ", "das ", "de "};
    char normalized[256];
    const char *part;
    size_t used = 0;
    if (memoria_concept_normalize(entity, normalized, sizeof(normalized)) != MEMORIA_CONCEPT_OK)
        return 0;
    part = normalized;
    for (size_t i = 0; i < sizeof(articles) / sizeof(articles[0]); ++i) {
        size_t length = strlen(articles[i]);
        if (strncmp(part, articles[i], length) == 0) {
            part += length;
            break;
        }
    }
    if (strlen(part) >= capacity) return 0;
    strcpy(surface, part);
    while (*part) {
        size_t consumed = strcspn(part, " ");
        const char *replacement = part;
        size_t length = consumed;
        for (size_t i = 0; i < sizeof(aliases) / sizeof(aliases[0]); ++i) {
            size_t surface_length = strlen(aliases[i].surface);
            if (strncmp(part, aliases[i].surface, surface_length) == 0 &&
                (part[surface_length] == 0 || part[surface_length] == ' ')) {
                replacement = aliases[i].canonical;
                length = strlen(replacement);
                consumed = surface_length;
                break;
            }
        }
        if (used + length + (used != 0) >= capacity) return 0;
        if (used) key[used++] = ' ';
        memcpy(key + used, replacement, length);
        used += length;
        part += consumed;
        if (*part == ' ') ++part;
    }
    key[used] = 0;
    return used != 0;
}

static const char *attribute_question(const char *query, char *entity, char *surface, size_t capacity) {
    static const struct {
        const char *prefix;
        const char *property;
    } forms[] = {
        {"de que cor e", "color"},
        {"qual e a cor", "color"},
        {"qual a cor", "color"},
        {"quanto pesa", "weight"},
        {"qual e o peso", "weight"},
        {"quem dirige", "driver"},
        {"quem instalou", "installer"},
        {"onde guardaram", "location"},
        {"em que dia entregaram", "delivery_day"},
        {"em que dia foi entregue", "delivery_day"},
        {"em que dia chegou", "arrival_day"},
        {"quem e responsavel pelo", "caretaker"},
        {"quem e responsavel pela", "caretaker"},
        {"quem cuida", "caretaker"},
        {"a quem pertence", "owner"},
        {"qual o horario de saida", "departure_time"},
        {"qual e o horario de saida", "departure_time"},
        {"qual o horario de partida", "departure_time"},
    };
    char normalized[256];
    if (memoria_concept_normalize(query, normalized, sizeof(normalized)) != MEMORIA_CONCEPT_OK)
        return NULL;
    for (size_t i = 0; i < sizeof(forms) / sizeof(forms[0]); ++i) {
        size_t length = strlen(forms[i].prefix);
        if (strncmp(normalized, forms[i].prefix, length) == 0 && normalized[length] == ' ' &&
            attribute_entity_key(normalized + length + 1, entity, surface, capacity))
            return forms[i].property;
    }
    return NULL;
}

static int try_attribute_response(
    memoria_mobile_handle *h, const char *query, const char *namespace_id,
    const char *concept_namespace, memoria_mobile_buffer *out, memoria_mobile_status *status
) {
    char entity[96], entity_surface[96], subject[96], subject_surface[96], selected_surface[96];
    char relations[1024];
    const char *property;
    const turn_row *selected = NULL;
    memoria_relation result = {0};
    const memoria_concept_index *concepts = NULL;
    memoria_concept_resolution identity = {0};
    int value_conflict = 0, ambiguous_alias = 0, exact_match = 0;

    if (contains_word_ci(query, "na ordem") || contains_word_ci(query, "entre as ordens") ||
        temporal_query_flags(query, NULL, NULL)) return 0;
    property = attribute_question(query, entity, entity_surface, sizeof(entity));
    if (!property) return 0;

    if (concept_namespace[0]) {
        concepts = memoria_concept_runtime_index(h->concept_runtime);
        identity = memoria_concept_resolve(concepts, concept_namespace, entity_surface);
        if (identity.reason == MEMORIA_CONCEPT_REASON_AMBIGUOUS) {
            *status = set_response(out,
                "{\"status\":\"UNRESOLVED\",\"attribute_resolution_used\":true,"
                "\"reason\":\"attribute entity is ambiguous in the concept catalog\"}",
                MEMORIA_MOBILE_UNRESOLVED);
            return 1;
        }
    }
    const int confirmed_identity = identity.status == MEMORIA_CONCEPT_HIT;
    for (size_t i = 0; i < h->turn_count; ++i) {
        const turn_row *turn = &h->turns[i];
        memoria_relation relation = {0};
        if (!turn_namespace_matches(turn, namespace_id) || turn->superseded || turn->superseded_by[0] ||
            !memoria_lineage_is_factual_root_type(turn->source_type) || turn->authority < 0.5 ||
            !turn->text || strchr(turn->text, '?') ||
            !memoria_extract_attribute_relation(turn->text, &relation) ||
            strcmp(property, relation.predicate) != 0 ||
            !attribute_entity_key(relation.subject, subject, subject_surface, sizeof(subject))) continue;

        int exact = 0;
        if (confirmed_identity) {
            memoria_concept_resolution source_identity =
                memoria_concept_resolve(concepts, concept_namespace, subject_surface);
            if (source_identity.status != MEMORIA_CONCEPT_HIT ||
                strcmp(source_identity.concept_id, identity.concept_id) != 0) continue;
        } else {
            if (strcmp(entity, subject) != 0) continue;
            exact = strcmp(entity_surface, subject_surface) == 0;
            if (exact_match && !exact) continue;
            if (selected && exact == exact_match && strcmp(selected_surface, subject_surface) != 0) {
                ambiguous_alias = 1;
                continue;
            }
        }
        if (!selected || exact > exact_match || turn->order > selected->order) {
            if (exact > exact_match) ambiguous_alias = 0;
            exact_match = exact;
            selected = turn;
            result = relation;
            strcpy(selected_surface, subject_surface);
            value_conflict = 0;
        } else if (turn->order == selected->order && strcasecmp(result.object, relation.object) != 0) {
            value_conflict = 1;
        }
    }
    if (!selected || ambiguous_alias || value_conflict) {
        *status = set_response(out,
            "{\"status\":\"UNRESOLVED\",\"attribute_resolution_used\":true}",
            MEMORIA_MOBILE_UNRESOLVED);
        return 1;
    }
    char *text = json_escape(selected->text);
    char *time = json_escape(selected->created_time);
    char *source_id = json_escape(selected->memory_id);
    if (!text || !time || !source_id ||
        !memoria_relations_to_json(&result, 1, selected->memory_id, relations, sizeof(relations))) {
        *status = MEMORIA_MOBILE_INTERNAL_ERROR;
    } else {
        *status = set_responsef(out, MEMORIA_MOBILE_OK,
            "{\"status\":\"HIT\",\"attribute_resolution_used\":true,\"confidence\":%.6f,"
            "\"selected_context\":\"%s\",\"memory_ids\":[\"%s\"],\"relations\":%s,"
            "\"provenance\":[{\"memory_id\":\"%s\",\"source_type\":\"%s\",\"source_authority\":%.6f,"
            "\"ultimate_source_memory_id\":\"%s\",\"created_order\":%ld,\"created_time\":\"%s\"}]}",
            result.confidence * selected->authority, text, source_id, relations,
            source_id, selected->source_type, selected->authority, source_id, selected->order, time);
    }
    free(text);
    free(time);
    free(source_id);
    return 1;
}

static void free_turn(turn_row *r) { memoria_persistence_free_turn(r); }
static void free_episode(episode_row *r) { memoria_persistence_free_episode(r); }

static int ensure_turn_capacity(memoria_mobile_handle *h, size_t needed) {
    turn_row *resized;
    size_t old_capacity, new_capacity;
    if (!h) return 0;
    if (needed <= h->turn_capacity) return 1;
    old_capacity = h->turn_capacity;
    new_capacity = old_capacity ? old_capacity : INITIAL_TURN_CAPACITY;
    while (new_capacity < needed) {
        if (new_capacity > ((size_t)-1) / 2u) {
            new_capacity = needed;
            break;
        }
        new_capacity *= 2u;
    }
    if (new_capacity > ((size_t)-1) / sizeof(*resized)) return 0;
    resized = (turn_row *)realloc(h->turns, new_capacity * sizeof(*resized));
    if (!resized) return 0;
    memset(resized + old_capacity, 0, (new_capacity - old_capacity) * sizeof(*resized));
    h->turns = resized;
    h->turn_capacity = new_capacity;
    return 1;
}

static int ensure_semantic_capacity(memoria_mobile_handle *h, size_t needed) {
    memoria_semantic_source *resized;
    size_t old_capacity, new_capacity;
    if (!h) return 0;
    if (needed <= h->semantic_capacity) return 1;
    old_capacity = h->semantic_capacity;
    new_capacity = old_capacity ? old_capacity : INITIAL_TURN_CAPACITY;
    while (new_capacity < needed) {
        if (new_capacity > ((size_t)-1) / 2u) {
            new_capacity = needed;
            break;
        }
        new_capacity *= 2u;
    }
    if (new_capacity > ((size_t)-1) / sizeof(*resized)) return 0;
    resized = (memoria_semantic_source *)realloc(h->semantic_sources, new_capacity * sizeof(*resized));
    if (!resized) return 0;
    memset(resized + old_capacity, 0, (new_capacity - old_capacity) * sizeof(*resized));
    h->semantic_sources = resized;
    h->semantic_capacity = new_capacity;
    return 1;
}


static int ensure_episode_capacity(memoria_mobile_handle *h, size_t needed) {
    episode_row *resized;
    size_t old_capacity, new_capacity;
    if (!h) return 0;
    if (needed <= h->episode_capacity) return 1;
    old_capacity = h->episode_capacity;
    new_capacity = old_capacity ? old_capacity : INITIAL_EPISODE_CAPACITY;
    while (new_capacity < needed) {
        if (new_capacity > ((size_t)-1) / 2u) { new_capacity = needed; break; }
        new_capacity *= 2u;
    }
    if (new_capacity > ((size_t)-1) / sizeof(*resized)) return 0;
    resized = (episode_row *)realloc(h->episodes, new_capacity * sizeof(*resized));
    if (!resized) return 0;
    memset(resized + old_capacity, 0, (new_capacity - old_capacity) * sizeof(*resized));
    h->episodes = resized;
    h->episode_capacity = new_capacity;
    return 1;
}


static int source_triggers_semantic_consolidation(const char *source_type) {
    if (!source_type) return 0;
    return strcmp(source_type, "user_assertion") == 0 ||
           strcmp(source_type, "user_correction") == 0 ||
           strcmp(source_type, "direct_observation") == 0 ||
           strcmp(source_type, "external_import") == 0;
}

static void maybe_auto_semantic_consolidate(memoria_mobile_handle *h, const turn_row *trigger) {
    memoria_semantic_candidate candidates[8];
    size_t count, i;
    if (!h || !trigger || !source_triggers_semantic_consolidation(trigger->source_type) || trigger->relation_count == 0)
        return;
    memset(candidates, 0, sizeof(candidates));
    count = memoria_semantic_consolidation_from_turns(h->turns, h->turn_count, 2, candidates, 8);
    for (i = 0; i < count; ++i) {
        char request_json[8192];
        memoria_mobile_buffer req;
        memoria_mobile_buffer derived_out = {0};
        if (!memoria_semantic_consolidation_request_json(
                &candidates[i], (long)h->turn_count + 1, request_json, sizeof(request_json)))
            continue;
        req.data = (const uint8_t *)request_json;
        req.size = strlen(request_json);
        (void)memoria_mobile_learn_turn_json(h, req, &derived_out);
        if (derived_out.data) memoria_mobile_free_buffer(derived_out);
    }
}

uint32_t memoria_mobile_abi_version(void) { return MEMORIA_MOBILE_ABI_VERSION; }

memoria_mobile_status memoria_mobile_open(const char *data_dir, const char *organization_id, memoria_mobile_handle **out_handle) {
    memoria_mobile_handle *h;
    size_t turns = 0, episodes = 0, i;
    unsigned long sequence = 0;
    if (!data_dir || !organization_id || !out_handle || !*data_dir || !*organization_id)
        return MEMORIA_MOBILE_INVALID_ARGUMENT;
    *out_handle = NULL;
    h = (memoria_mobile_handle *)calloc(1, sizeof(*h));
    if (!h) return MEMORIA_MOBILE_INTERNAL_ERROR;
    h->data_dir = dup_string(data_dir);
    h->organization_id = dup_string(organization_id);
    if (!h->data_dir || !h->organization_id ||
        !memoria_persistence_open(data_dir, organization_id, &h->persistence) ||
        !memoria_persistence_meta(h->persistence, &turns, &episodes, &sequence) ||
        !memoria_concept_runtime_open_shared(
            memoria_persistence_bdr_handle(h->persistence),
            organization_id,
            &h->concept_runtime
        ) ||
        !memoria_structural_text_runtime_open_shared(
            memoria_persistence_bdr_handle(h->persistence),
            organization_id,
            STRUCTURAL_MAX_WITHIN_DISTANCE,
            STRUCTURAL_MAX_EVENT_LAG,
            STRUCTURAL_FORGETTING_RATE,
            &h->structural_text_runtime
        )) {
        memoria_mobile_close(h);
        return MEMORIA_MOBILE_PERSISTENCE_ERROR;
    }
    if (turns && !ensure_turn_capacity(h, turns)) {
        memoria_mobile_close(h);
        return MEMORIA_MOBILE_INTERNAL_ERROR;
    }
    for (i = 0; i < turns; ++i) {
        if (!memoria_persistence_load_turn(h->persistence, i + 1, &h->turns[i])) {
            memoria_mobile_close(h);
            return MEMORIA_MOBILE_PERSISTENCE_ERROR;
        }
    }
    h->turn_count = turns;
    if (!memory_index_rebuild(h)) {
        memoria_mobile_close(h);
        return MEMORIA_MOBILE_INTERNAL_ERROR;
    }
    if (episodes && !ensure_episode_capacity(h, episodes)) {
        memoria_mobile_close(h);
        return MEMORIA_MOBILE_INTERNAL_ERROR;
    }
    for (i = 0; i < episodes; ++i) {
        if (!memoria_persistence_load_episode(h->persistence, i + 1, &h->episodes[i])) {
            memoria_mobile_close(h);
            return MEMORIA_MOBILE_PERSISTENCE_ERROR;
        }
    }
    h->episode_count = episodes;
    h->sequence = sequence;
    *out_handle = h;
    return MEMORIA_MOBILE_OK;
}

memoria_mobile_status memoria_mobile_learn_turn_json(memoria_mobile_handle *h, memoria_mobile_buffer req, memoria_mobile_buffer *out) {
    char *json, *text, *role, *id, *namespace_id, *source_type, *root, *created_time;
    char *corrections[MAX_CORRECTIONS] = {0};
    char *parents[MAX_PARENTS] = {0};
    char *relation_ids[MAX_RELATIONS_PER_TURN] = {0};
    const char *relation_id_ptrs[MAX_RELATIONS_PER_TURN] = {0};
    size_t correction_slots[MAX_CORRECTIONS] = {0};
    char idbuf[64], relations_json[4096];
    turn_row candidate;
    size_t correction_count = 0, parent_count = 0, relation_id_count = 0, i, unique_count = 0;
    int relation_ids_present = 0;
    long order;
    double authority;
    unsigned long next_sequence;
    memoria_mobile_status response_status;
    if (!h || !req.data || !req.size || !out) return MEMORIA_MOBILE_INVALID_ARGUMENT;
    if (!ensure_turn_capacity(h, h->turn_count + 1u)) return MEMORIA_MOBILE_INTERNAL_ERROR;
    memset(&candidate, 0, sizeof(candidate));
    json = buffer_to_string(req);
    if (!json) return MEMORIA_MOBILE_INTERNAL_ERROR;
    text = json_string(json, "text");
    role = json_string(json, "role");
    id = json_string(json, "memory_id");
    namespace_id = json_string(json, "namespace");
    if (!namespace_id) namespace_id = dup_string("");
    source_type = json_string(json, "source_type");
    root = json_string(json, "ultimate_source_memory_id");
    created_time = json_string(json, "timestamp");
    if (!created_time || !created_time[0]) {
        free(created_time);
        created_time = utc_now_iso8601();
    }
    correction_count = json_string_array(json, "corrects_memory_ids", corrections, MAX_CORRECTIONS);
    parent_count = json_string_array(json, "parent_memory_ids", parents, MAX_PARENTS);
    order = json_long(json, "order", (long)h->turn_count + 1);
    authority = json_double(json, "source_authority", -1.0);
    if (!text || !role || !namespace_id || !created_time || (correction_count && strcmp(role, "user") != 0)) {
        free_string_array(parents,parent_count); free_string_array(corrections, correction_count);
        free(json); free(text); free(role); free(id); free(namespace_id); free(source_type); free(root); free(created_time);
        return MEMORIA_MOBILE_INVALID_ARGUMENT;
    }
    next_sequence = h->sequence;
    if (!id) {
        ++next_sequence;
        snprintf(idbuf, sizeof(idbuf), "mobile:%lu", next_sequence);
        id = dup_string(idbuf);
    }
    if (!source_type) {
        if (correction_count) source_type = dup_string("user_correction");
        else source_type = dup_string(strcmp(role, "user") == 0 ? "user_assertion" : "assistant_generated");
    }
    if (authority < 0.0)
        authority = (strcmp(source_type, "user_assertion") == 0 || strcmp(source_type, "user_correction") == 0) ? 1.0 : 0.35;
    if (!id || !source_type) {
        free_string_array(parents,parent_count); free_string_array(corrections, correction_count);
        free(json); free(text); free(role); free(id); free(namespace_id); free(source_type); free(root); free(created_time);
        return MEMORIA_MOBILE_INTERNAL_ERROR;
    }
    for (i = 0; i < parent_count; ++i) {
        memory_ref ref = {0};
        size_t k;
        if (!parents[i] || !*parents[i] || strlen(parents[i]) >= MEMORIA_PERSIST_MEMORY_ID_CAP ||
            !find_memory_ref(h,parents[i],namespace_id,&ref)) {
            free_string_array(parents,parent_count); free_string_array(corrections, correction_count);
            free(json); free(text); free(role); free(id); free(namespace_id); free(source_type); free(root); free(created_time);
            return MEMORIA_MOBILE_INVALID_ARGUMENT;
        }
        for (k = 0; k < candidate.parent_count; ++k) if (strcmp(candidate.parent_memory_ids[k],parents[i]) == 0) break;
        if (k == candidate.parent_count) {
            if (candidate.parent_count >= MAX_PARENTS) {
                free_string_array(parents,parent_count); free_string_array(corrections, correction_count);
                free(json); free(text); free(role); free(id); free(namespace_id); free(source_type); free(root); free(created_time);
                return MEMORIA_MOBILE_INVALID_ARGUMENT;
            }
            snprintf(candidate.parent_memory_ids[candidate.parent_count++],MEMORIA_PERSIST_MEMORY_ID_CAP,"%s",parents[i]);
        }
    }
    for (i = 0; i < correction_count; ++i) {
        size_t j, k;
        turn_row *prior = find_turn_in_namespace(h, corrections[i], namespace_id);
        if (!prior) {
            free_string_array(parents,parent_count); free_string_array(corrections, correction_count);
            free(json); free(text); free(role); free(id); free(namespace_id); free(source_type); free(root); free(created_time);
            return MEMORIA_MOBILE_INVALID_ARGUMENT;
        }
        for (j = 0; j < h->turn_count && &h->turns[j] != prior; ++j) {}
        if (j == h->turn_count) {
            free_string_array(parents,parent_count); free_string_array(corrections, correction_count);
            free(json); free(text); free(role); free(id); free(namespace_id); free(source_type); free(root); free(created_time);
            return MEMORIA_MOBILE_INTERNAL_ERROR;
        }
        for (k = 0; k < unique_count; ++k) if (correction_slots[k] == j + 1u) break;
        if (k == unique_count) correction_slots[unique_count++] = j + 1u;
        for (k = 0; k < candidate.parent_count; ++k) if (strcmp(candidate.parent_memory_ids[k],corrections[i]) == 0) break;
        if (k == candidate.parent_count) {
            if (candidate.parent_count >= MAX_PARENTS) {
                free_string_array(parents,parent_count); free_string_array(corrections, correction_count);
                free(json); free(text); free(role); free(id); free(namespace_id); free(source_type); free(root); free(created_time);
                return MEMORIA_MOBILE_INVALID_ARGUMENT;
            }
            snprintf(candidate.parent_memory_ids[candidate.parent_count++],MEMORIA_PERSIST_MEMORY_ID_CAP,"%s",corrections[i]);
        }
    }
    if (traceable_source_type(source_type) && candidate.parent_count) {
        lineage_root derived = {0};
        lineage_root best = {0};
        int found = 0;
        for (i = 0; i < candidate.parent_count; ++i) if (active_lineage_root(h,candidate.parent_memory_ids[i],namespace_id,&derived)) {
            if (better_root(&derived,&best,found)) { best=derived; found=1; }
        }
        free(root); root = dup_string(found ? best.memory_id : candidate.parent_memory_ids[0]);
    } else if (!root) {
        root = dup_string(id);
    }
    if (!root || strlen(created_time) >= sizeof(candidate.created_time)) {
        free_string_array(parents,parent_count); free_string_array(corrections, correction_count);
        free(json); free(text); free(role); free(id); free(namespace_id); free(source_type); free(root); free(created_time);
        return MEMORIA_MOBILE_INVALID_ARGUMENT;
    }
    candidate.memory_id = id;
    candidate.namespace_id = namespace_id;
    candidate.text = text;
    candidate.role = role;
    candidate.source_type = source_type;
    candidate.ultimate_source_memory_id = root;
    candidate.authority = authority;
    candidate.order = order;
    candidate.superseded = 0;
    snprintf(candidate.created_time,sizeof(candidate.created_time),"%s",created_time);
    candidate.relation_count = memoria_extract_relations(text, candidate.relations, MAX_RELATIONS_PER_TURN);
    relation_ids_present = strstr(json, "\"relation_memory_ids\"") != NULL;
    if (relation_ids_present)
        relation_id_count = json_string_array(json, "relation_memory_ids", relation_ids, MAX_RELATIONS_PER_TURN);
    if (relation_ids_present && relation_id_count < candidate.relation_count) {
        free_string_array(relation_ids, relation_id_count); free_string_array(parents,parent_count);
        free_string_array(corrections, correction_count); free(created_time);
        free(json); free_turn(&candidate); return MEMORIA_MOBILE_INVALID_ARGUMENT;
    }
    for (i = 0; i < candidate.relation_count; ++i) {
        int written;
        if (relation_ids_present) {
            if (!relation_ids[i] || !relation_ids[i][0] || strlen(relation_ids[i]) >= sizeof(candidate.relation_memory_ids[i])) {
                free_string_array(relation_ids, relation_id_count); free_string_array(parents,parent_count);
                free_string_array(corrections, correction_count); free(created_time);
                free(json); free_turn(&candidate); return MEMORIA_MOBILE_INVALID_ARGUMENT;
            }
            snprintf(candidate.relation_memory_ids[i], sizeof(candidate.relation_memory_ids[i]), "%s", relation_ids[i]);
        } else {
            written = snprintf(candidate.relation_memory_ids[i], sizeof(candidate.relation_memory_ids[i]), "%s#relation:%zu", id, i);
            if (written < 0 || (size_t)written >= sizeof(candidate.relation_memory_ids[i])) {
                free_string_array(relation_ids, relation_id_count); free_string_array(parents,parent_count);
                free_string_array(corrections, correction_count); free(created_time);
                free(json); free_turn(&candidate); return MEMORIA_MOBILE_INVALID_ARGUMENT;
            }
        }
        relation_id_ptrs[i] = candidate.relation_memory_ids[i];
    }
    if (!memory_index_reserve(h, h->memory_index_count + 1u + candidate.relation_count)) {
        free_string_array(relation_ids, relation_id_count); free_string_array(parents,parent_count);
        free_string_array(corrections, correction_count); free(created_time);
        free(json); free_turn(&candidate); return MEMORIA_MOBILE_INTERNAL_ERROR;
    }
    if (!memoria_relations_to_json_with_ids(candidate.relations, relation_id_ptrs, candidate.relation_count, id, relations_json, sizeof(relations_json))) {
        free_string_array(relation_ids, relation_id_count); free_string_array(parents,parent_count);
        free_string_array(corrections, correction_count); free(created_time);
        free(json); free_turn(&candidate); return MEMORIA_MOBILE_INTERNAL_ERROR;
    }
    if (!memoria_persistence_save_turn_with_supersessions(
            h->persistence, h->turn_count + 1, next_sequence, &candidate,
            correction_slots, unique_count, candidate.memory_id)) {
        free_string_array(relation_ids, relation_id_count); free_string_array(parents,parent_count);
        free_string_array(corrections, correction_count); free(created_time);
        free(json); free_turn(&candidate); return MEMORIA_MOBILE_PERSISTENCE_ERROR;
    }
    for (i = 0; i < unique_count; ++i) {
        turn_row *prior = &h->turns[correction_slots[i] - 1u];
        prior->superseded = 1;
        snprintf(prior->superseded_by,sizeof(prior->superseded_by),"%s",candidate.memory_id);
    }
    {
        size_t inserted_turn = h->turn_count;
        int index_ok = 1;
        h->turns[h->turn_count++] = candidate;
        index_ok = memory_index_insert_prepared(h, inserted_turn, -1, candidate.memory_id, candidate.namespace_id);
        for (i = 0; index_ok && i < candidate.relation_count; ++i)
            if (candidate.relation_memory_ids[i][0])
                index_ok = memory_index_insert_prepared(h, inserted_turn, (int)i, candidate.relation_memory_ids[i], candidate.namespace_id);
        if (!index_ok) {
            free(h->memory_index);
            h->memory_index = NULL;
            h->memory_index_capacity = 0;
            h->memory_index_count = 0;
        }
    }
    h->sequence = next_sequence;
    maybe_auto_semantic_consolidate(h, &h->turns[h->turn_count - 1u]);
    response_status = set_responsef(out, MEMORIA_MOBILE_OK,
             "{\"status\":\"OK\",\"stored_memory_ids\":[\"%s\"],\"relations\":%s,\"unresolved\":%s,\"native_relation_extraction\":true,\"durable\":true,\"correction_applied\":%s,\"parent_count\":%lu}",
             id, relations_json, candidate.relation_count ? "false" : "true", unique_count ? "true" : "false",
             (unsigned long)candidate.parent_count);
    free_string_array(relation_ids, relation_id_count); free_string_array(parents,parent_count);
    free_string_array(corrections, correction_count); free(created_time);
    free(json);
    return response_status;
}

memoria_mobile_status memoria_mobile_resolve_context_json(memoria_mobile_handle *h, memoria_mobile_buffer req, memoria_mobile_buffer *out) {
    char *json, *query, *namespace_id, *concept_namespace, *ctx, *st, *root, *created_time;
    char relations_json[4096];
    memoria_semantic_source *sources = NULL;
    memoria_semantic_result r;
    memoria_trajectory_result tr;
    size_t i, window_count = 0;
    int trajectory_mode, concept_retry_used = 0;
    memoria_mobile_status response_status;
    if (!h || !req.data || !req.size || !out) return MEMORIA_MOBILE_INVALID_ARGUMENT;
    json = buffer_to_string(req);
    if (!json) return MEMORIA_MOBILE_INTERNAL_ERROR;
    query = json_string(json, "query");
    namespace_id = json_string(json, "namespace");
    concept_namespace = json_string(json, "concept_namespace");
    if (!namespace_id) namespace_id = dup_string("");
    if (!concept_namespace) concept_namespace = dup_string("");
    if (!query || !namespace_id || !concept_namespace) {
        free(query); free(namespace_id); free(concept_namespace); free(json);
        return MEMORIA_MOBILE_INVALID_ARGUMENT;
    }
    if (h->turn_count == 0) {
        free(namespace_id); free(concept_namespace); free(query); free(json);
        return unresolved(out, "native memory store is empty");
    }
    if (try_attribute_response(h, query, namespace_id, concept_namespace, out, &response_status)) {
        free(query); free(namespace_id); free(concept_namespace); free(json);
        return response_status;
    }
    size_t source_count = 0;
resolve_attempt:
    if (try_temporal_response(h, query, namespace_id, concept_namespace, NULL, out, &response_status)) {
        free(namespace_id); free(concept_namespace); free(query); free(json);
        return response_status;
    }
    /* Temporal evidence is resolved directly from durable turns. Only
     * prepare semantic sources if recall proceeds through that route. */
    if (!sources) {
        if (!ensure_semantic_capacity(h, h->turn_count)) {
            free(query); free(namespace_id); free(concept_namespace); free(json);
            return MEMORIA_MOBILE_INTERNAL_ERROR;
        }
        sources = h->semantic_sources;
        for (i = 0; i < h->turn_count; ++i) {
            lineage_root lineage = {0};
            if (!turn_namespace_matches(&h->turns[i], namespace_id) ||
                !active_lineage_root(h,h->turns[i].memory_id,namespace_id,&lineage)) continue;
            sources[source_count].memory_id = h->turns[i].memory_id;
            sources[source_count].text = h->turns[i].text;
            sources[source_count].authority = lineage.authority;
            sources[source_count].order = h->turns[i].order;
            sources[source_count].source_type = h->turns[i].source_type;
            sources[source_count].ultimate_source_memory_id = lineage.memory_id;
            ++source_count;
        }
    }
    trajectory_mode = memoria_trajectory_resolve_json(json, query, sources, source_count, &tr, &window_count);
    if (trajectory_mode < 0) {
        free(namespace_id); free(concept_namespace); free(query); free(json);
        return MEMORIA_MOBILE_INVALID_ARGUMENT;
    }
    if (trajectory_mode == 1 && tr.hit && tr.memory_count == 2) {
        turn_row *first_turn = find_turn_in_namespace(h, tr.memory_ids[0], namespace_id);
        turn_row *second_turn = find_turn_in_namespace(h, tr.memory_ids[1], namespace_id);
        char first_relations[4096], second_relations[4096];
        char *first_ctx = NULL, *second_ctx = NULL;
        char *first_id = NULL, *second_id = NULL;
        char *first_type = NULL, *second_type = NULL;
        char *first_root = NULL, *second_root = NULL;

        if (!first_turn || !second_turn) {
            free(namespace_id); free(concept_namespace); free(query); free(json);
            return unresolved(out, "selected multi-source trajectory memory missing from native state");
        }
        if (!memoria_relations_to_json(first_turn->relations, first_turn->relation_count,
                                       first_turn->memory_id, first_relations, sizeof(first_relations)) ||
            !memoria_relations_to_json(second_turn->relations, second_turn->relation_count,
                                       second_turn->memory_id, second_relations, sizeof(second_relations))) {
            free(namespace_id); free(concept_namespace); free(query); free(json);
            return MEMORIA_MOBILE_INTERNAL_ERROR;
        }

        first_ctx = json_escape(first_turn->text);
        second_ctx = json_escape(second_turn->text);
        first_id = json_escape(first_turn->memory_id);
        second_id = json_escape(second_turn->memory_id);
        first_type = json_escape(first_turn->source_type ? first_turn->source_type : "");
        second_type = json_escape(second_turn->source_type ? second_turn->source_type : "");
        first_root = json_escape(first_turn->ultimate_source_memory_id ? first_turn->ultimate_source_memory_id : "");
        second_root = json_escape(second_turn->ultimate_source_memory_id ? second_turn->ultimate_source_memory_id : "");
        if (!first_ctx || !second_ctx || !first_id || !second_id || !first_type || !second_type || !first_root || !second_root) {
            free(first_ctx); free(second_ctx); free(first_id); free(second_id);
            free(first_type); free(second_type); free(first_root); free(second_root);
            free(namespace_id); free(concept_namespace); free(query); free(json);
            return MEMORIA_MOBILE_INTERNAL_ERROR;
        }

        response_status = set_responsef(out, MEMORIA_MOBILE_OK,
            "{\"status\":\"HIT\",\"confidence\":%.6f,\"memory_ids\":[\"%s\",\"%s\"],\"selected_context\":\"SOURCE_1: %s\\nSOURCE_2: %s\",\"relations\":[],\"relations_by_memory\":[{\"memory_id\":\"%s\",\"relations\":%s},{\"memory_id\":\"%s\",\"relations\":%s}],\"trajectory_used\":true,\"conversation_window_count\":%lu,\"temporal_state_used\":false,\"multi_source_used\":true,\"provenance\":[{\"memory_id\":\"%s\",\"source_type\":\"%s\",\"source_authority\":%.6f,\"ultimate_source_memory_id\":\"%s\"},{\"memory_id\":\"%s\",\"source_type\":\"%s\",\"source_authority\":%.6f,\"ultimate_source_memory_id\":\"%s\"}]}",
            tr.confidence, first_id, second_id, first_ctx, second_ctx,
            first_id, first_relations, second_id, second_relations,
            (unsigned long)window_count,
            first_id, first_type, first_turn->authority, first_root,
            second_id, second_type, second_turn->authority, second_root);

        free(first_ctx); free(second_ctx); free(first_id); free(second_id);
        free(first_type); free(second_type); free(first_root); free(second_root);
        free(namespace_id); free(concept_namespace); free(query); free(json);
        return response_status;
    }

    if (trajectory_mode == 1) {
        if (!tr.hit) {
            memoria_concept_rewrite_result rewrite;
            if (!concept_retry_used && concept_namespace[0]) {
                rewrite = memoria_concept_rewrite_query(
                    memoria_concept_runtime_index(h->concept_runtime), concept_namespace, query, 6u
                );
                if (rewrite.status == MEMORIA_CONCEPT_REWRITE_REWRITTEN &&
                    rewrite.rewritten_query[0] && strcmp(rewrite.rewritten_query, query) != 0) {
                    char *retry_query = dup_string(rewrite.rewritten_query);
                    if (!retry_query) {
                        free(namespace_id); free(concept_namespace); free(query); free(json);
                        return MEMORIA_MOBILE_INTERNAL_ERROR;
                    }
                    free(query);
                    query = retry_query;
                    concept_retry_used = 1;
                    goto resolve_attempt;
                }
            }
            free(namespace_id); free(concept_namespace); free(query); free(json);
            return unresolved(out, "no justified active trajectory source");
        }
        for (i = 0; i < h->turn_count && (strcmp(h->turns[i].memory_id, tr.memory_id) != 0 || !turn_namespace_matches(&h->turns[i], namespace_id)); ++i) {}
        if (i == h->turn_count) {
            free(namespace_id); free(concept_namespace); free(query); free(json);
            return unresolved(out, "selected trajectory source missing from native state");
        }
        r.hit = 1;
        r.memory_id = h->turns[i].memory_id;
        r.confidence = tr.confidence;
        r.source_type = h->turns[i].source_type;
        r.source_authority = h->turns[i].authority;
        r.ultimate_source_memory_id = h->turns[i].ultimate_source_memory_id;
    } else {
        r = memoria_semantic_resolve_sources(query, sources, source_count);
    }
    if (!r.hit) {
        memoria_concept_rewrite_result rewrite;
        if (!concept_retry_used && concept_namespace[0]) {
            rewrite = memoria_concept_rewrite_query(
                memoria_concept_runtime_index(h->concept_runtime), concept_namespace, query, 6u
            );
            if (rewrite.status == MEMORIA_CONCEPT_REWRITE_REWRITTEN &&
                rewrite.rewritten_query[0] && strcmp(rewrite.rewritten_query, query) != 0) {
                char *retry_query = dup_string(rewrite.rewritten_query);
                if (!retry_query) {
                    free(namespace_id); free(concept_namespace); free(query); free(json);
                    return MEMORIA_MOBILE_INTERNAL_ERROR;
                }
                free(query);
                query = retry_query;
                concept_retry_used = 1;
                goto resolve_attempt;
            }
        }
        free(namespace_id); free(concept_namespace); free(query); free(json);
        return unresolved(out, "no justified native semantic source");
    }
    for (i = 0; i < h->turn_count && (strcmp(h->turns[i].memory_id, r.memory_id) != 0 || !turn_namespace_matches(&h->turns[i], namespace_id)); ++i) {}
    if (i == h->turn_count) {
        free(namespace_id); free(concept_namespace); free(query); free(json);
        return unresolved(out, "selected source missing from native state");
    }
    if (try_temporal_response(h, query, namespace_id, concept_namespace, &h->turns[i], out, &response_status)) {
        free(namespace_id); free(concept_namespace); free(query); free(json);
        return response_status;
    }
    free(namespace_id); free(concept_namespace); free(query); free(json);
    if (!turn_relations_to_json(&h->turns[i], relations_json, sizeof(relations_json)))
        return MEMORIA_MOBILE_INTERNAL_ERROR;
    ctx = json_escape(h->turns[i].text);
    st = json_escape(r.source_type ? r.source_type : "");
    root = json_escape(r.ultimate_source_memory_id ? r.ultimate_source_memory_id : "");
    created_time = json_escape(h->turns[i].created_time);
    if (!ctx || !st || !root || !created_time) { free(ctx); free(st); free(root); free(created_time); return MEMORIA_MOBILE_INTERNAL_ERROR; }
    response_status = set_responsef(out, MEMORIA_MOBILE_OK,
             "{\"status\":\"HIT\",\"confidence\":%.6f,\"memory_ids\":[\"%s\"],\"selected_context\":\"%s\",\"relations\":%s,\"trajectory_used\":%s,\"conversation_window_count\":%lu,\"temporal_state_used\":false,\"provenance\":[{\"memory_id\":\"%s\",\"source_type\":\"%s\",\"source_authority\":%.6f,\"ultimate_source_memory_id\":\"%s\",\"created_order\":%ld,\"created_time\":\"%s\"}]}",
             r.confidence, r.memory_id, ctx, relations_json,
             trajectory_mode == 1 && tr.used_window ? "true" : "false",
             (unsigned long)(trajectory_mode == 1 ? window_count : 0),
             r.memory_id, st, r.source_authority, root, h->turns[i].order, created_time);
    free(ctx); free(st); free(root); free(created_time);
    return response_status;
}

memoria_mobile_status memoria_mobile_observe_structural_text_json(
    memoria_mobile_handle *h,
    memoria_mobile_buffer request_json,
    memoria_mobile_buffer *response_json
) {
    char *json = NULL;
    char *hierarchy_id = NULL;
    char *source_id = NULL;
    char *source_kind = NULL;
    char *text = NULL;
    char *escaped_hierarchy = NULL;
    long sequence;
    size_t distinct_before, distinct_after;
    int duplicate = 0;
    memoria_mobile_status status = MEMORIA_MOBILE_INVALID_ARGUMENT;
    if (!h || !h->structural_text_runtime ||
        !request_json.data || !request_json.size || !response_json)
        return MEMORIA_MOBILE_INVALID_ARGUMENT;
    response_json->data = NULL;
    response_json->size = 0;

    json = buffer_to_string(request_json);
    if (!json) return MEMORIA_MOBILE_INTERNAL_ERROR;
    hierarchy_id = json_string(json, "hierarchy_id");
    source_id = json_string(json, "source_id");
    source_kind = json_string(json, "source_kind");
    text = json_string(json, "text");
    sequence = json_long(json, "sequence", -1);
    if (!source_kind) source_kind = dup_string("unknown");
    if (!hierarchy_id || !hierarchy_id[0] ||
        !source_id || !source_id[0] ||
        !source_kind || !source_kind[0] ||
        !text || !text[0] || sequence < 0)
        goto done;

    distinct_before = memoria_structural_text_runtime_distinct_trail_count(
        h->structural_text_runtime, hierarchy_id);
    if (!memoria_structural_text_runtime_observe(
            h->structural_text_runtime,
            hierarchy_id,
            source_id,
            source_kind,
            (unsigned long)sequence,
            text,
            &duplicate)) {
        status = set_response(
            response_json,
            "{\"status\":\"ERROR\",\"reason\":\"structural observation rejected\"}",
            MEMORIA_MOBILE_INVALID_ARGUMENT
        );
        goto done;
    }
    distinct_after = memoria_structural_text_runtime_distinct_trail_count(
        h->structural_text_runtime, hierarchy_id);

    escaped_hierarchy = json_escape(hierarchy_id);
    if (!escaped_hierarchy) {
        status = MEMORIA_MOBILE_INTERNAL_ERROR;
        goto done;
    }
    status = set_responsef(
        response_json,
        MEMORIA_MOBILE_OK,
        "{\"status\":\"OK\",\"semantic_projection\":false,"
        "\"hierarchy_id\":\"%s\",\"duplicate\":%s,\"new_trail\":%s,"
        "\"observation_count\":%zu,\"hierarchy_count\":%zu,"
        "\"distinct_trail_count\":%zu,\"edge_count\":%zu}",
        escaped_hierarchy,
        duplicate ? "true" : "false",
        distinct_after > distinct_before ? "true" : "false",
        memoria_structural_text_runtime_observation_count(h->structural_text_runtime),
        memoria_structural_text_runtime_hierarchy_count(h->structural_text_runtime),
        distinct_after,
        memoria_structural_text_runtime_edge_count(h->structural_text_runtime, hierarchy_id)
    );

done:
    free(escaped_hierarchy);
    free(hierarchy_id);
    free(source_id);
    free(source_kind);
    free(text);
    free(json);
    return status;
}

static memoria_mobile_status mobile_resolve_linked_reply_evidence(
    memoria_mobile_handle *h,
    const char *hierarchy_id,
    const char *query,
    const char *target_source_id,
    unsigned long target_sequence,
    size_t top_k,
    memoria_mobile_buffer *out
) {
    memoria_structural_reply_witness *witnesses = NULL;
    mobile_response_builder builder = {0};
    char *escaped_hierarchy = NULL;
    size_t *first = NULL, *occurrences = NULL, *regions = NULL;
    size_t count = 0u, distinct = 0u, repeated = 0u, i, group;
    memoria_mobile_status status = MEMORIA_MOBILE_INTERNAL_ERROR;
    if (!memoria_structural_text_runtime_linked_replies_at(
            h->structural_text_runtime, query,
            target_source_id ? hierarchy_id : NULL, target_source_id,
            target_sequence, &witnesses, &count, &distinct))
        return status;
    escaped_hierarchy = json_escape(hierarchy_id);
    if (!escaped_hierarchy) goto done_linked_evidence;
    if (distinct) {
        first = malloc(distinct * sizeof(*first));
        occurrences = calloc(distinct, sizeof(*occurrences));
        regions = calloc(distinct, sizeof(*regions));
        if (!first || !occurrences || !regions) goto done_linked_evidence;
        for (group = 0u; group < distinct; ++group) first[group] = (size_t)-1;
    }
    for (i = 0u; i < count; ++i) {
        const memoria_structural_reply_witness *item = &witnesses[i];
        size_t j;
        if (item->repeats_query) { ++repeated; continue; }
        group = item->reply_group_index;
        if (group >= distinct) goto done_linked_evidence;
        if (first[group] == (size_t)-1) first[group] = i;
        ++occurrences[group];
        for (j = 0u; j < i; ++j)
            if (!witnesses[j].repeats_query &&
                witnesses[j].reply_group_index == group &&
                strcmp(witnesses[j].hierarchy_id, item->hierarchy_id) == 0)
                break;
        if (j == i) ++regions[group];
    }
    if (!mobile_response_appendf(&builder,
            "{\"status\":\"%s\",\"qualified\":false,"
            "\"selection_used\":false,\"semantic_projection\":false,"
            "\"trajectory_used\":false,"
            "\"evidence_boundary\":\"explicit_reply_only\","
            "\"evidence_scope\":\"%s\","
            "\"hierarchy_id\":\"%s\",\"answer\":null,"
            "\"reason\":%s,\"distinct_reply_trails\":%zu,"
            "\"competing_reply_trails\":%s,"
            "\"explicit_reply_occurrences\":%zu,"
            "\"repeat_question_links\":%zu,"
            "\"groups_truncated\":%s,\"groups\":[",
            distinct > 1u ? "CONFLICT" : distinct ? "CANDIDATES" : "UNRESOLVED",
            target_source_id ? "exact_target" : "matching_targets",
            escaped_hierarchy,
            distinct ? "null" : "\"NO_EXPLICIT_REPLY_EVIDENCE\"",
            distinct, distinct > 1u ? "true" : "false", count, repeated,
            distinct > top_k ? "true" : "false")) goto done_linked_evidence;
    for (group = 0u; group < distinct && group < top_k; ++group) {
        const memoria_structural_reply_witness *representative;
        char *text = NULL;
        size_t emitted = 0u;
        if (first[group] == (size_t)-1) goto done_linked_evidence;
        representative = &witnesses[first[group]];
        text = json_escape(representative->reply_text);
        if (!text) goto done_linked_evidence;
        if (!mobile_response_appendf(&builder,
                "%s{\"group_index\":%zu,\"trail_address\":\"%s\","
                "\"representative_text\":\"%s\","
                "\"occurrences\":%zu,\"source_regions\":%zu,"
                "\"sources_truncated\":%s,\"sources\":[",
                group ? "," : "", group,
                representative->reply_trail_address, text,
                occurrences[group], regions[group],
                occurrences[group] > 16u ? "true" : "false")) {
            free(text);
            goto done_linked_evidence;
        }
        free(text);
        for (i = 0u; i < count && emitted < 16u; ++i) {
            const memoria_structural_reply_witness *item = &witnesses[i];
            char *hierarchy = NULL, *question = NULL;
            char *reply = NULL, *kind = NULL, *source_text = NULL;
            int written;
            if (item->repeats_query || item->reply_group_index != group)
                continue;
            hierarchy = json_escape(item->hierarchy_id);
            question = json_escape(item->question_source_id);
            reply = json_escape(item->reply_source_id);
            kind = json_escape(item->reply_source_kind);
            source_text = json_escape(item->reply_text);
            written = hierarchy && question && reply && kind && source_text &&
                mobile_response_appendf(&builder,
                    "%s{\"hierarchy_id\":\"%s\","
                    "\"question_source_id\":\"%s\","
                    "\"question_sequence\":%lu,"
                    "\"question_match\":\"%s\","
                    "\"source_id\":\"%s\",\"source_kind\":\"%s\","
                    "\"sequence\":%lu,\"text\":\"%s\"}",
                    emitted ? "," : "", hierarchy, question,
                    item->question_sequence,
                    item->embedded_question ? "EMBEDDED" : "EXACT",
                    reply, kind, item->reply_sequence, source_text);
            free(hierarchy); free(question); free(reply);
            free(kind); free(source_text);
            if (!written) goto done_linked_evidence;
            ++emitted;
        }
        if (!mobile_response_appendf(&builder, "]}"))
            goto done_linked_evidence;
    }
    if (!mobile_response_appendf(&builder, "]}"))
        goto done_linked_evidence;
    status = set_response(out, builder.data, MEMORIA_MOBILE_UNRESOLVED);
done_linked_evidence:
    free(first); free(occurrences); free(regions);
    free(escaped_hierarchy);
    free(builder.data);
    free(witnesses);
    return status;
}

memoria_mobile_status memoria_mobile_resolve_structural_text_json(
    memoria_mobile_handle *h,
    memoria_mobile_buffer request_json,
    memoria_mobile_buffer *response_json
) {
    char *json = NULL;
    char *hierarchy_id = NULL;
    char *query = NULL;
    char *mode = NULL;
    char *target_source_id = NULL;
    char *escaped_hierarchy = NULL;
    memoria_structural_text_context *contexts = NULL;
    size_t context_count = 0u;
    mobile_response_builder builder = {0};
    long top_k_value;
    long target_sequence;
    size_t top_k;
    size_t i;
    memoria_mobile_status status = MEMORIA_MOBILE_INVALID_ARGUMENT;
    if (!h || !h->structural_text_runtime ||
        !request_json.data || !request_json.size || !response_json)
        return MEMORIA_MOBILE_INVALID_ARGUMENT;
    response_json->data = NULL;
    response_json->size = 0;

    json = buffer_to_string(request_json);
    if (!json) return MEMORIA_MOBILE_INTERNAL_ERROR;
    hierarchy_id = json_string(json, "hierarchy_id");
    query = json_string(json, "query");
    mode = json_string(json, "mode");
    target_source_id = json_string(json, "target_source_id");
    target_sequence = json_long(json, "target_sequence", -1);
    top_k_value = json_long(json, "top_k", 3);
    if (!hierarchy_id || !hierarchy_id[0] ||
        !query || !query[0] ||
        top_k_value < 1 || top_k_value > 16 ||
        ((target_source_id != NULL || target_sequence >= 0) &&
         (!mode || strcmp(mode, "linked_reply_evidence") != 0 ||
          !target_source_id || !target_source_id[0] || target_sequence < 0)) ||
        (mode && strcmp(mode, "window_group") != 0 &&
         strcmp(mode, "personal_evidence") != 0 &&
         strcmp(mode, "linked_reply_evidence") != 0))
        goto done;
    top_k = (size_t)top_k_value;

    if (mode && strcmp(mode, "linked_reply_evidence") == 0) {
        status = mobile_resolve_linked_reply_evidence(
            h, hierarchy_id, query, target_source_id,
            (unsigned long)(target_sequence < 0 ? 0 : target_sequence),
            top_k, response_json);
        goto done;
    }

    if (!(mode && strcmp(mode, "personal_evidence") == 0 ?
        memoria_structural_text_runtime_resolve_personal_evidence(
            h->structural_text_runtime, hierarchy_id, query, top_k,
            &contexts, &context_count
        ) : mode ? memoria_structural_text_runtime_resolve_window_group(
            h->structural_text_runtime, hierarchy_id, query, top_k,
            &contexts, &context_count
        ) : memoria_structural_text_runtime_resolve(
            h->structural_text_runtime, hierarchy_id, query, top_k,
            &contexts, &context_count
        ))) {
        status = MEMORIA_MOBILE_INTERNAL_ERROR;
        goto done;
    }

    escaped_hierarchy = json_escape(hierarchy_id);
    if (!escaped_hierarchy) {
        status = MEMORIA_MOBILE_INTERNAL_ERROR;
        goto done;
    }

    if (context_count == 0u) {
        if (mode && strcmp(mode, "window_group") == 0) {
            status = set_responsef(
                response_json, MEMORIA_MOBILE_UNRESOLVED,
                "{\"status\":\"UNRESOLVED\",\"semantic_projection\":false,"
                "\"hierarchy_id\":\"%s\",\"contexts\":[],"
                "\"window_id\":\"%s\",\"window_revision\":%zu,"
                "\"trajectory_used\":false,"
                "\"observation_count\":%zu,\"edge_count\":%zu}",
                escaped_hierarchy, escaped_hierarchy,
                memoria_structural_text_runtime_window_revision(
                    h->structural_text_runtime, hierarchy_id),
                memoria_structural_text_runtime_observation_count(h->structural_text_runtime),
                memoria_structural_text_runtime_edge_count(h->structural_text_runtime, hierarchy_id)
            );
        } else {
            status = set_responsef(
                response_json, MEMORIA_MOBILE_UNRESOLVED,
                "{\"status\":\"UNRESOLVED\",\"semantic_projection\":false,"
                "\"hierarchy_id\":\"%s\",\"contexts\":[],"
                "\"observation_count\":%zu,\"edge_count\":%zu}",
                escaped_hierarchy,
                memoria_structural_text_runtime_observation_count(h->structural_text_runtime),
                memoria_structural_text_runtime_edge_count(h->structural_text_runtime, hierarchy_id)
            );
        }
        goto done;
    }

    if (!mobile_response_appendf(
            &builder,
            mode && strcmp(mode, "personal_evidence") == 0 ?
            "{\"status\":\"CANDIDATES\",\"qualified\":false,\"semantic_projection\":false,"
            "\"hierarchy_id\":\"%s\",\"contexts\":[" :
            "{\"status\":\"HIT\",\"semantic_projection\":false,"
            "\"hierarchy_id\":\"%s\",\"contexts\":[", escaped_hierarchy))
        goto internal_error;

    for (i = 0; i < context_count; ++i) {
        const memoria_structural_text_context *context = &contexts[i];
        char *source_text = json_escape(context->source_text);
        char *source_id = json_escape(context->source_id);
        char *source_kind = json_escape(context->source_kind);
        char *source_hierarchy = json_escape(context->source_hierarchy_id);
        size_t j;
        if (!source_text || !source_id || !source_kind || !source_hierarchy) {
            free(source_text); free(source_id); free(source_kind);
            free(source_hierarchy);
            goto internal_error;
        }
        if (!mobile_response_appendf(
                &builder,
                "%s{\"source_text\":\"%s\",\"source_id\":\"%s\","
                "\"source_hierarchy_id\":\"%s\","
                "\"source_kind\":\"%s\",\"sequence\":%lu,"
                "\"score\":%.17g,\"exact_overlap\":%zu,\"surface_overlap\":%zu,"
                "\"association_mass\":%.17g,\"repetitions\":%zu,"
                "\"source_ids\":[",
                i ? "," : "",
                source_text,
                source_id,
                source_hierarchy,
                source_kind,
                context->sequence,
                context->score,
                context->exact_overlap,
                context->surface_overlap,
                context->association_mass,
                context->repetitions)) {
            free(source_text); free(source_id); free(source_kind);
            free(source_hierarchy);
            goto internal_error;
        }
        free(source_text); free(source_id); free(source_kind);
        free(source_hierarchy);

        for (j = 0; j < context->source_id_count; ++j) {
            char *evidence_id = json_escape(context->source_ids[j]);
            if (!evidence_id ||
                !mobile_response_appendf(
                    &builder,
                    "%s\"%s\"",
                    j ? "," : "",
                    evidence_id ? evidence_id : "")) {
                free(evidence_id);
                goto internal_error;
            }
            free(evidence_id);
        }
        if (mode && strcmp(mode, "window_group") == 0) {
            if (!mobile_response_appendf(&builder, "],\"occurrences\":["))
                goto internal_error;
            for (j = 0; j < context->occurrence_count; ++j) {
                const memoria_structural_text_occurrence *item =
                    &context->occurrences[j];
                char *id = json_escape(item->source_id);
                char *text = json_escape(item->source_text);
                char *kind = json_escape(item->source_kind);
                int written = id && text && kind && mobile_response_appendf(
                    &builder,
                    "%s{\"source_id\":\"%s\",\"source_text\":\"%s\","
                    "\"source_kind\":\"%s\",\"sequence\":%lu}",
                    j ? "," : "", id, text, kind, item->sequence
                );
                free(id); free(text); free(kind);
                if (!written) goto internal_error;
            }
        }
        if (!mobile_response_appendf(&builder, "]}"))
            goto internal_error;
    }

    if (mode && strcmp(mode, "window_group") == 0) {
        if (!mobile_response_appendf(
                &builder,
                "],\"window_id\":\"%s\",\"window_revision\":%zu,"
                "\"trajectory_used\":false,"
                "\"observation_count\":%zu,\"edge_count\":%zu}",
                escaped_hierarchy,
                memoria_structural_text_runtime_window_revision(
                    h->structural_text_runtime, hierarchy_id),
                memoria_structural_text_runtime_observation_count(h->structural_text_runtime),
                memoria_structural_text_runtime_edge_count(h->structural_text_runtime, hierarchy_id)))
            goto internal_error;
    } else if (!mobile_response_appendf(
            &builder,
            "],\"observation_count\":%zu,\"edge_count\":%zu}",
            memoria_structural_text_runtime_observation_count(h->structural_text_runtime),
            memoria_structural_text_runtime_edge_count(h->structural_text_runtime, hierarchy_id)))
        goto internal_error;

    status = set_response(response_json, builder.data,
        mode && strcmp(mode, "personal_evidence") == 0 ?
        MEMORIA_MOBILE_UNRESOLVED : MEMORIA_MOBILE_OK);
    goto done;

internal_error:
    status = MEMORIA_MOBILE_INTERNAL_ERROR;

done:
    free(builder.data);
    memoria_structural_text_contexts_free(contexts, context_count);
    free(escaped_hierarchy);
    free(hierarchy_id);
    free(query);
    free(mode);
    free(target_source_id);
    free(json);
    return status;
}

memoria_mobile_status memoria_mobile_store_episode_json(memoria_mobile_handle *h, memoria_mobile_buffer req, memoria_mobile_buffer *out) {
    char *json, *id, *session_id, *role, *text, *timestamp, *event_type, *topics, *source_type, *root;
    char idbuf[64];
    episode_row candidate;
    long order;
    double authority;
    unsigned long next_sequence;
    memoria_mobile_status response_status;
    if (!h || !req.data || !req.size || !out) return MEMORIA_MOBILE_INVALID_ARGUMENT;
    if (!ensure_episode_capacity(h, h->episode_count + 1u)) return MEMORIA_MOBILE_INTERNAL_ERROR;
    memset(&candidate, 0, sizeof(candidate));
    json = buffer_to_string(req);
    if (!json) return MEMORIA_MOBILE_INTERNAL_ERROR;
    id = json_string(json, "episode_id");
    session_id = json_string(json, "session_id");
    role = json_string(json, "role");
    text = json_string(json, "text");
    timestamp = json_string(json, "timestamp");
    event_type = json_string(json, "event_type");
    topics = json_string(json, "topics_csv");
    source_type = json_string(json, "source_type");
    root = json_string(json, "ultimate_source_memory_id");
    order = json_long(json, "order", (long)h->episode_count + 1);
    authority = json_double(json, "source_authority", -1.0);
    if (!role || !text) {
        free(json); free(id); free(session_id); free(role); free(text); free(timestamp); free(event_type); free(topics); free(source_type); free(root);
        return MEMORIA_MOBILE_INVALID_ARGUMENT;
    }
    next_sequence = h->sequence;
    if (!id) {
        ++next_sequence;
        snprintf(idbuf, sizeof(idbuf), "episode:%lu", next_sequence);
        id = dup_string(idbuf);
    }
    if (!session_id) session_id = dup_string("");
    if (!source_type) source_type = dup_string(strcmp(role, "user") == 0 ? "user_assertion" : "assistant_generated");
    if (authority < 0.0) authority = strcmp(source_type, "user_assertion") == 0 ? 1.0 : 0.35;
    if (!root) root = dup_string(id);
    if (!timestamp || !timestamp[0]) {
        free(timestamp);
        timestamp = utc_now_iso8601();
    }
    if (!event_type) event_type = dup_string("");
    if (!topics) topics = dup_string("");
    if (!id || !session_id || !source_type || !root || !timestamp || !event_type || !topics) {
        free(json); free(id); free(session_id); free(role); free(text); free(timestamp); free(event_type); free(topics); free(source_type); free(root);
        return MEMORIA_MOBILE_INTERNAL_ERROR;
    }
    candidate.episode_id = id;
    candidate.session_id = session_id;
    candidate.role = role;
    candidate.text = text;
    candidate.timestamp = timestamp;
    candidate.event_type = event_type;
    candidate.topics_csv = topics;
    candidate.source_type = source_type;
    candidate.ultimate_source_memory_id = root;
    candidate.authority = authority;
    candidate.order = order;
    candidate.superseded = 0;
    if (!memoria_persistence_save_episode(h->persistence, h->episode_count + 1, next_sequence, &candidate)) {
        free(json); free_episode(&candidate); return MEMORIA_MOBILE_PERSISTENCE_ERROR;
    }
    h->episodes[h->episode_count++] = candidate;
    h->sequence = next_sequence;
    response_status = set_responsef(out, MEMORIA_MOBILE_OK,
        "{\"status\":\"OK\",\"episode_id\":\"%s\",\"durable\":true}", id);
    free(json);
    return response_status;
}

memoria_mobile_status memoria_mobile_recall_episode_json(memoria_mobile_handle *h, memoria_mobile_buffer req, memoria_mobile_buffer *out) {
    char *json, *query, *session_id, *role, *event_type, *topics, *ctx, *st, *root;
    memoria_episode_source *eps = NULL;
    memoria_episode_result r;
    size_t i, episode_count = 0;
    memoria_mobile_status response_status;
    if (!h || !req.data || !req.size || !out) return MEMORIA_MOBILE_INVALID_ARGUMENT;
    if (h->episode_count) {
        eps = (memoria_episode_source *)calloc(h->episode_count, sizeof(*eps));
        if (!eps) return MEMORIA_MOBILE_INTERNAL_ERROR;
    }
    json = buffer_to_string(req);
    if (!json) return MEMORIA_MOBILE_INTERNAL_ERROR;
    query = json_string(json, "query");
    session_id = json_string(json, "session_id");
    role = json_string(json, "role");
    event_type = json_string(json, "event_type");
    topics = json_string(json, "topics_csv");
    if (!query) { free(eps); free(json); free(session_id); free(role); free(event_type); free(topics); return MEMORIA_MOBILE_INVALID_ARGUMENT; }
    for (i = 0; i < h->episode_count; ++i) {
        episode_row *e = &h->episodes[i];
        if (strcmp(session_id ? session_id : "", e->session_id ? e->session_id : "") != 0) continue;
        eps[episode_count].episode_id = e->episode_id;
        eps[episode_count].role = e->role;
        eps[episode_count].text = e->text;
        eps[episode_count].order = e->order;
        eps[episode_count].timestamp = e->timestamp;
        eps[episode_count].event_type = e->event_type;
        eps[episode_count].topics_csv = e->topics_csv;
        eps[episode_count].source_type = e->source_type;
        eps[episode_count].source_authority = e->authority;
        eps[episode_count].ultimate_source_memory_id = e->ultimate_source_memory_id;
        eps[episode_count].superseded = e->superseded;
        ++episode_count;
    }
    r = memoria_episode_recall_latest(query, role, event_type, topics, eps, episode_count);
    free(eps);
    free(query); free(session_id); free(role); free(event_type); free(topics); free(json);
    if (!r.hit) return unresolved(out, "no justified native episode");
    ctx = json_escape(r.text);
    st = json_escape(r.source_type ? r.source_type : "");
    root = json_escape(r.ultimate_source_memory_id ? r.ultimate_source_memory_id : "");
    if (!ctx || !st || !root) { free(ctx); free(st); free(root); return MEMORIA_MOBILE_INTERNAL_ERROR; }
    response_status = set_responsef(out, MEMORIA_MOBILE_OK,
             "{\"status\":\"HIT\",\"confidence\":%.6f,\"episode_ids\":[\"%s\"],\"selected_context\":\"%s\",\"order\":%ld,\"timestamp\":\"%s\",\"event_type\":\"%s\",\"topics_csv\":\"%s\",\"source_type\":\"%s\",\"source_authority\":%.6f,\"ultimate_source_memory_id\":\"%s\"}",
             r.confidence, r.episode_id, ctx, r.order, r.timestamp ? r.timestamp : "",
             r.event_type ? r.event_type : "", r.topics_csv ? r.topics_csv : "",
             st, r.source_authority, root);
    free(ctx); free(st); free(root);
    return response_status;
}

memoria_mobile_status memoria_mobile_export_snapshot_json(
    memoria_mobile_handle *h,
    memoria_mobile_buffer req,
    memoria_mobile_buffer *out
) {
    char *request = NULL;
    char *snapshot = NULL;
    long turn_offset, turn_limit, episode_offset, episode_limit;
    memoria_diagnostic_page page;
    memoria_mobile_status status;

    if (!h || !out) return MEMORIA_MOBILE_INVALID_ARGUMENT;
    if (req.data && req.size) request = buffer_to_string(req);
    else request = dup_string("{}");
    if (!request) return MEMORIA_MOBILE_INTERNAL_ERROR;

    turn_offset = json_long(request, "turn_offset", 0);
    turn_limit = json_long(request, "turn_limit", 0);
    episode_offset = json_long(request, "episode_offset", 0);
    episode_limit = json_long(request, "episode_limit", 0);
    if (turn_offset < 0 || turn_limit < 0 || episode_offset < 0 || episode_limit < 0) {
        free(request);
        return MEMORIA_MOBILE_INVALID_ARGUMENT;
    }

    page.turn_offset = (size_t)turn_offset;
    page.turn_limit = (size_t)turn_limit;
    page.episode_offset = (size_t)episode_offset;
    page.episode_limit = (size_t)episode_limit;

    snapshot = memoria_diagnostic_export_json(
        h->organization_id,
        h->sequence,
        h->turns,
        h->turn_count,
        h->episodes,
        h->episode_count,
        page
    );
    free(request);
    if (!snapshot) return MEMORIA_MOBILE_INTERNAL_ERROR;
    status = set_response(out, snapshot, MEMORIA_MOBILE_OK);
    free(snapshot);
    return status;
}

memoria_mobile_status memoria_mobile_link_structural_reply_json(
    memoria_mobile_handle *h,
    memoria_mobile_buffer req,
    memoria_mobile_buffer *out
) {
    char *request = NULL, *hierarchy = NULL, *source = NULL, *target = NULL;
    char *escaped_hierarchy = NULL, *escaped_source = NULL, *escaped_target = NULL;
    long sequence, target_sequence;
    int duplicate = 0;
    memoria_mobile_status status = MEMORIA_MOBILE_INVALID_ARGUMENT;
    if (!h || !h->structural_text_runtime || !req.data || !req.size || !out)
        return status;
    out->data = NULL;
    out->size = 0u;
    request = buffer_to_string(req);
    if (!request) return MEMORIA_MOBILE_INTERNAL_ERROR;
    hierarchy = json_string(request, "hierarchy_id");
    source = json_string(request, "source_id");
    target = json_string(request, "reply_to_source_id");
    sequence = json_long(request, "sequence", -1);
    target_sequence = json_long(request, "reply_to_sequence", -1);
    if (!hierarchy || !hierarchy[0] || !source || !source[0] ||
        !target || !target[0] || sequence < 0 || target_sequence < 0 ||
        target_sequence >= sequence) goto done_link;
    if (!memoria_structural_text_runtime_link_reply(
            h->structural_text_runtime, hierarchy, source,
            (unsigned long)sequence, target, (unsigned long)target_sequence,
            &duplicate)) goto done_link;
    escaped_hierarchy = json_escape(hierarchy);
    escaped_source = json_escape(source);
    escaped_target = json_escape(target);
    if (!escaped_hierarchy || !escaped_source || !escaped_target) {
        status = MEMORIA_MOBILE_INTERNAL_ERROR;
        goto done_link;
    }
    status = set_responsef(out, MEMORIA_MOBILE_OK,
        "{\"status\":\"OK\",\"qualified\":false,\"relation\":\"reply_to\","
        "\"hierarchy_id\":\"%s\",\"source_id\":\"%s\",\"sequence\":%ld,"
        "\"reply_to_source_id\":\"%s\",\"reply_to_sequence\":%ld,"
        "\"duplicate\":%s,\"reply_link_count\":%zu}",
        escaped_hierarchy, escaped_source, sequence, escaped_target,
        target_sequence, duplicate ? "true" : "false",
        memoria_structural_text_runtime_reply_link_count(h->structural_text_runtime));
done_link:
    free(request); free(hierarchy); free(source); free(target);
    free(escaped_hierarchy); free(escaped_source); free(escaped_target);
    return status;
}

static int mobile_append_reply_to(
    mobile_response_builder *builder,
    const memoria_structural_text_runtime *runtime,
    const memoria_structural_text_observation_view *item
) {
    memoria_structural_reply_link_view link = {0};
    char *target;
    int written;
    if (!memoria_structural_text_runtime_reply_to(runtime, item->hierarchy_id,
            item->source_id, item->sequence, &link))
        return mobile_response_appendf(builder, "null");
    target = json_escape(link.reply_to_source_id);
    written = target && mobile_response_appendf(builder,
        "{\"source_id\":\"%s\",\"sequence\":%lu}",
        target, link.reply_to_sequence);
    free(target);
    return written;
}

memoria_mobile_status memoria_mobile_export_structural_text_json(
    memoria_mobile_handle *h,
    memoria_mobile_buffer req,
    memoria_mobile_buffer *out
) {
    char *request;
    long requested_offset, requested_limit;
    size_t offset, limit, count, end, i;
    mobile_response_builder builder = {0};
    memoria_mobile_status status;
    if (!h || !h->structural_text_runtime || !out) return MEMORIA_MOBILE_INVALID_ARGUMENT;
    request = req.data && req.size ? buffer_to_string(req) : dup_string("{}");
    if (!request) return MEMORIA_MOBILE_INTERNAL_ERROR;
    requested_offset = json_long(request, "offset", 0);
    requested_limit = json_long(request, "limit", 32);
    free(request);
    if (requested_offset < 0 || requested_limit < 1 || requested_limit > 64)
        return MEMORIA_MOBILE_INVALID_ARGUMENT;

    count = memoria_structural_text_runtime_observation_count(h->structural_text_runtime);
    offset = (size_t)requested_offset < count ? (size_t)requested_offset : count;
    limit = (size_t)requested_limit;
    end = count - offset < limit ? count : offset + limit;
    if (!mobile_response_appendf(&builder,
            "{\"status\":\"OK\",\"format\":\"memoria.mobile.structural-text.v1\","
            "\"count\":%zu,\"page\":{\"offset\":%zu,\"limit\":%zu,"
            "\"returned\":%zu,\"next_offset\":",
            count, offset, limit, end - offset)) goto fail;
    if (end < count) {
        if (!mobile_response_appendf(&builder, "%zu", end)) goto fail;
    } else if (!mobile_response_appendf(&builder, "null")) goto fail;
    if (!mobile_response_appendf(&builder, "},\"observations\":[")) goto fail;
    for (i = offset; i < end; ++i) {
        memoria_structural_text_observation_view observation = {0};
        char *hierarchy, *id, *kind, *text;
        int written;
        if (!memoria_structural_text_runtime_observation_at(
                h->structural_text_runtime, i, &observation)) goto fail;
        hierarchy = json_escape(observation.hierarchy_id);
        id = json_escape(observation.source_id);
        kind = json_escape(observation.source_kind);
        text = json_escape(observation.text);
        written = hierarchy && id && kind && text && mobile_response_appendf(
            &builder,
            "%s{\"hierarchy_id\":\"%s\",\"source_id\":\"%s\","
            "\"source_kind\":\"%s\",\"sequence\":%lu,\"text\":\"%s\","
            "\"reply_to\":",
            i == offset ? "" : ",", hierarchy, id, kind, observation.sequence, text);
        free(hierarchy); free(id); free(kind); free(text);
        if (!written || !mobile_append_reply_to(&builder,
                h->structural_text_runtime, &observation) ||
            !mobile_response_appendf(&builder, "}")) goto fail;
    }
    if (!mobile_response_appendf(&builder, "]}")) goto fail;
    status = set_response(out, builder.data, MEMORIA_MOBILE_OK);
    free(builder.data);
    return status;
fail:
    free(builder.data);
    return MEMORIA_MOBILE_INTERNAL_ERROR;
}

static int window_observation_compare(const void *a, const void *b) {
    const memoria_structural_text_observation_view *left = a;
    const memoria_structural_text_observation_view *right = b;
    if (left->sequence < right->sequence) return -1;
    if (left->sequence > right->sequence) return 1;
    return strcmp(left->source_id, right->source_id);
}

static unsigned long long window_token_bytes(
    unsigned long long value, const char *text
) {
    const unsigned char *bytes = (const unsigned char *)text;
    while (*bytes) {
        value ^= *bytes++;
        value *= 1099511628211ULL;
    }
    value ^= 0xffu;
    return value * 1099511628211ULL;
}

memoria_mobile_status memoria_mobile_read_structural_window_json(
    memoria_mobile_handle *h,
    memoria_mobile_buffer req,
    memoria_mobile_buffer *out
) {
    char *request = NULL, *hierarchy = NULL, *expected = NULL, *escaped = NULL;
    memoria_structural_text_observation_view *records = NULL;
    mobile_response_builder builder = {0};
    size_t count, total, offset, end, i, filled = 0u;
    long requested_offset, requested_limit;
    unsigned long long fingerprint = 14695981039346656037ULL;
    char token[17];
    memoria_mobile_status status = MEMORIA_MOBILE_INVALID_ARGUMENT;
    if (!h || !h->structural_text_runtime || !req.data || !req.size || !out)
        return status;
    out->data = NULL;
    out->size = 0u;
    request = buffer_to_string(req);
    if (!request) return MEMORIA_MOBILE_INTERNAL_ERROR;
    hierarchy = json_string(request, "hierarchy_id");
    expected = json_string(request, "expected_token");
    requested_offset = json_long(request, "offset", 0);
    requested_limit = json_long(request, "limit", 32);
    if (!hierarchy || !hierarchy[0] || requested_offset < 0 ||
        requested_limit < 1 || requested_limit > 64) goto done;
    count = memoria_structural_text_runtime_window_revision(
        h->structural_text_runtime, hierarchy);
    total = memoria_structural_text_runtime_observation_count(
        h->structural_text_runtime);
    if (count) {
        records = malloc(count * sizeof(*records));
        if (!records) { status = MEMORIA_MOBILE_INTERNAL_ERROR; goto done; }
    }
    for (i = 0u; i < total; ++i) {
        memoria_structural_text_observation_view item = {0};
        if (!memoria_structural_text_runtime_observation_at(
                h->structural_text_runtime, i, &item)) goto internal_error_window;
        if (strcmp(item.hierarchy_id, hierarchy) == 0) {
            if (filled == count) goto internal_error_window;
            records[filled++] = item;
        }
    }
    if (filled != count) goto internal_error_window;
    if (count > 1u)
        qsort(records, count, sizeof(*records), window_observation_compare);
    fingerprint = window_token_bytes(fingerprint, hierarchy);
    for (i = 0u; i < count; ++i) {
        char sequence[32];
        memoria_structural_reply_link_view link = {0};
        snprintf(sequence, sizeof(sequence), "%lu", records[i].sequence);
        fingerprint = window_token_bytes(fingerprint, sequence);
        fingerprint = window_token_bytes(fingerprint, records[i].source_id);
        fingerprint = window_token_bytes(fingerprint, records[i].source_kind);
        fingerprint = window_token_bytes(fingerprint, records[i].text);
        if (memoria_structural_text_runtime_reply_to(
                h->structural_text_runtime, records[i].hierarchy_id,
                records[i].source_id, records[i].sequence, &link)) {
            snprintf(sequence, sizeof(sequence), "%lu", link.reply_to_sequence);
            fingerprint = window_token_bytes(fingerprint, link.reply_to_source_id);
            fingerprint = window_token_bytes(fingerprint, sequence);
        }
    }
    snprintf(token, sizeof(token), "%016llx", fingerprint);
    escaped = json_escape(hierarchy);
    if (!escaped) goto internal_error_window;
    if (expected && strcmp(expected, token) != 0) {
        status = set_responsef(out, MEMORIA_MOBILE_UNRESOLVED,
            "{\"status\":\"STALE_WINDOW\",\"window_id\":\"%s\","
            "\"window_revision\":%zu,\"window_token\":\"%s\","
            "\"observations\":[]}", escaped, count, token);
        goto done;
    }
    offset = (size_t)requested_offset < count ? (size_t)requested_offset : count;
    end = count - offset < (size_t)requested_limit ?
        count : offset + (size_t)requested_limit;
    if (!mobile_response_appendf(&builder,
            "{\"status\":\"OK\",\"window_id\":\"%s\","
            "\"window_revision\":%zu,\"window_token\":\"%s\","
            "\"page\":{\"offset\":%zu,\"returned\":%zu,\"next_offset\":",
            escaped, count, token, offset, end - offset)) goto internal_error_window;
    if (end < count) {
        if (!mobile_response_appendf(&builder, "%zu", end)) goto internal_error_window;
    } else if (!mobile_response_appendf(&builder, "null")) goto internal_error_window;
    if (!mobile_response_appendf(&builder, "},\"observations\":["))
        goto internal_error_window;
    for (i = offset; i < end; ++i) {
        const memoria_structural_text_observation_view *item = &records[i];
        char *id = json_escape(item->source_id);
        char *kind = json_escape(item->source_kind);
        char *text = json_escape(item->text);
        char *prev = i ? json_escape(records[i - 1u].source_id) : NULL;
        char *next = i + 1u < count ? json_escape(records[i + 1u].source_id) : NULL;
        int written = id && kind && text && (i == 0u || prev) &&
            (i + 1u == count || next) && mobile_response_appendf(&builder,
                "%s{\"source_id\":\"%s\",\"source_kind\":\"%s\","
                "\"sequence\":%lu,\"text\":\"%s\",\"prev_source_id\":",
                i == offset ? "" : ",", id, kind, item->sequence, text);
        if (written) written = prev ?
            mobile_response_appendf(&builder, "\"%s\"", prev) :
            mobile_response_appendf(&builder, "null");
        if (written) written = next ?
            mobile_response_appendf(&builder, ",\"next_source_id\":\"%s\"", next) :
            mobile_response_appendf(&builder, ",\"next_source_id\":null");
        free(id); free(kind); free(text); free(prev); free(next);
        if (!written || !mobile_response_appendf(&builder, ",\"reply_to\":") ||
            !mobile_append_reply_to(&builder, h->structural_text_runtime, item) ||
            !mobile_response_appendf(&builder, "}")) goto internal_error_window;
    }
    if (!mobile_response_appendf(&builder, "]}")) goto internal_error_window;
    status = set_response(out, builder.data, MEMORIA_MOBILE_OK);
    goto done;
internal_error_window:
    status = MEMORIA_MOBILE_INTERNAL_ERROR;
done:
    free(request); free(hierarchy); free(expected); free(escaped);
    free(records); free(builder.data);
    return status;
}

memoria_mobile_status memoria_mobile_probe_structural_regions_json(
    memoria_mobile_handle *h,
    memoria_mobile_buffer req,
    memoria_mobile_buffer *out
) {
    char *request = NULL, *query = NULL;
    memoria_structural_region_activation *regions = NULL;
    mobile_response_builder builder = {0};
    size_t count = 0u, unseen = 0u, i, returned;
    long limit;
    memoria_mobile_status status = MEMORIA_MOBILE_INVALID_ARGUMENT;
    if (!h || !h->structural_text_runtime || !req.data || !req.size || !out)
        return status;
    out->data = NULL;
    out->size = 0u;
    request = buffer_to_string(req);
    if (!request) return MEMORIA_MOBILE_INTERNAL_ERROR;
    query = json_string(request, "query");
    limit = json_long(request, "limit", 8);
    if (!query || !query[0] || limit < 1 || limit > 16) goto done;
    if (!memoria_structural_text_runtime_activate_regions(
            h->structural_text_runtime, query, &regions, &count, &unseen)) {
        status = MEMORIA_MOBILE_INTERNAL_ERROR;
        goto done;
    }
    returned = count < (size_t)limit ? count : (size_t)limit;
    if (!mobile_response_appendf(&builder,
            "{\"status\":\"%s\",\"qualified\":false,"
            "\"trajectory_used\":false,\"unseen_query_symbols\":%zu,"
            "\"region_count\":%zu,"
            "\"returned\":%zu,\"regions\":[",
            count ? "CANDIDATES" : "UNRESOLVED", unseen, count, returned))
        goto internal_error_regions;
    for (i = 0u; i < returned; ++i) {
        const memoria_structural_region_activation *region = &regions[i];
        char *id = json_escape(region->hierarchy_id);
        int written = id && mobile_response_appendf(&builder,
            "%s{\"hierarchy_id\":\"%s\",\"observation_count\":%zu,"
            "\"matching_count\":%zu,\"query_echo_count\":%zu,"
            "\"embedded_query_count\":%zu,\"distinct_count\":%zu,"
            "\"max_exact_overlap\":%zu,\"max_ordered_span\":%zu,"
            "\"first_sequence\":%lu,\"last_sequence\":%lu,\"witness\":",
            i ? "," : "", id, region->observation_count,
            region->matching_count, region->query_echo_count,
            region->embedded_query_count, region->distinct_count,
            region->max_exact_overlap, region->max_ordered_span,
            region->first_sequence, region->last_sequence);
        free(id);
        if (!written) goto internal_error_regions;
        if (region->witness_source_id) {
            char *source_id = json_escape(region->witness_source_id);
            char *source_kind = json_escape(region->witness_source_kind);
            written = source_id && source_kind && mobile_response_appendf(
                &builder,
                "{\"source_id\":\"%s\",\"source_kind\":\"%s\","
                "\"sequence\":%lu,\"ordered_span\":%zu}",
                source_id, source_kind, region->witness_sequence,
                region->max_ordered_span);
            free(source_id);
            free(source_kind);
        } else {
            written = mobile_response_appendf(&builder, "null");
        }
        if (!written || !mobile_response_appendf(&builder, "}"))
            goto internal_error_regions;
    }
    if (!mobile_response_appendf(&builder, "]}")) goto internal_error_regions;
    status = set_response(out, builder.data, MEMORIA_MOBILE_UNRESOLVED);
    goto done;
internal_error_regions:
    status = MEMORIA_MOBILE_INTERNAL_ERROR;
done:
    free(builder.data);
    memoria_structural_text_region_activations_free(regions, count);
    free(query);
    free(request);
    return status;
}

memoria_mobile_status memoria_mobile_probe_structural_trails_json(
    memoria_mobile_handle *h,
    memoria_mobile_buffer req,
    memoria_mobile_buffer *out
) {
    char *request = NULL, *query = NULL;
    memoria_structural_trail_recurrence *groups = NULL;
    mobile_response_builder builder = {0};
    size_t count = 0u, offset, end, i;
    size_t query_echo_occurrences = 0u;
    size_t embedded_payload_count = 0u, embedded_occurrences = 0u;
    long requested_offset, requested_limit;
    memoria_mobile_status status = MEMORIA_MOBILE_INVALID_ARGUMENT;
    if (!h || !h->structural_text_runtime || !req.data || !req.size || !out)
        return status;
    out->data = NULL;
    out->size = 0u;
    request = buffer_to_string(req);
    if (!request) return MEMORIA_MOBILE_INTERNAL_ERROR;
    query = json_string(request, "query");
    requested_offset = json_long(request, "offset", 0);
    requested_limit = json_long(request, "limit", 16);
    if (!query || !query[0] || requested_offset < 0 ||
        requested_limit < 1 || requested_limit > 64) goto done;
    if (!memoria_structural_text_runtime_trail_recurrence(
            h->structural_text_runtime, query, &groups, &count)) {
        status = MEMORIA_MOBILE_INTERNAL_ERROR;
        goto done;
    }
    for (i = 0u; i < count; ++i) {
        if (groups[i].query_echo)
            query_echo_occurrences += groups[i].occurrences;
        if (groups[i].contains_query_trail) {
            ++embedded_payload_count;
            embedded_occurrences += groups[i].occurrences;
        }
    }
    offset = (size_t)requested_offset < count ? (size_t)requested_offset : count;
    end = count - offset < (size_t)requested_limit ?
        count : offset + (size_t)requested_limit;
    if (!mobile_response_appendf(&builder,
            "{\"status\":\"%s\",\"qualified\":false,"
            "\"trajectory_used\":false,\"observation_count\":%zu,"
            "\"group_count\":%zu,\"query_echo_occurrences\":%zu,"
            "\"embedded_payload_count\":%zu,\"embedded_occurrences\":%zu,"
            "\"page\":{\"offset\":%zu,"
            "\"returned\":%zu,\"next_offset\":",
            count ? "CANDIDATES" : "UNRESOLVED",
            memoria_structural_text_runtime_observation_count(
                h->structural_text_runtime), count, query_echo_occurrences,
            embedded_payload_count, embedded_occurrences, offset, end - offset))
        goto internal_error_trails;
    if (end < count) {
        if (!mobile_response_appendf(&builder, "%zu", end))
            goto internal_error_trails;
    } else if (!mobile_response_appendf(&builder, "null"))
        goto internal_error_trails;
    if (!mobile_response_appendf(&builder, "},\"groups\":["))
        goto internal_error_trails;
    for (i = offset; i < end; ++i) {
        const memoria_structural_trail_recurrence *group = &groups[i];
        char *id = json_escape(group->source_id);
        char *hierarchy = json_escape(group->hierarchy_id);
        size_t j;
        int written = id && hierarchy && mobile_response_appendf(&builder,
            "%s{\"fingerprint\":\"%s\",\"source_id\":\"%s\","
            "\"hierarchy_id\":\"%s\",\"occurrences\":%zu,"
            "\"region_count\":%zu,\"exact_overlap\":%zu,"
            "\"query_echo\":%s,\"contains_query_trail\":%s,\"composition\":",
            i == offset ? "" : ",", group->fingerprint, id, hierarchy,
            group->occurrences, group->region_count, group->exact_overlap,
            group->query_echo ? "true" : "false",
            group->contains_query_trail ? "true" : "false");
        free(id); free(hierarchy);
        if (!written) goto internal_error_trails;
        if (group->composed_base_address[0]) {
            written = mobile_response_appendf(&builder,
                "{\"base_address\":\"%s\",\"prefix_symbols\":%zu,"
                "\"base_symbols\":%zu,\"suffix_symbols\":%zu,"
                "\"positions\":%zu}", group->composed_base_address,
                group->embedded_start, group->embedded_length,
                group->symbol_count - group->embedded_start -
                    group->embedded_length, group->embedded_positions);
        } else {
            written = mobile_response_appendf(&builder, "null");
        }
        if (!written || !mobile_response_appendf(&builder,
            ",\"branch_address\":\"%s\","
            "\"branch_depth\":%zu,\"divergent_trail_count\":%zu,"
            "\"region_ids\":[",
            group->branch_address,
            group->branch_depth, group->divergent_trail_count))
            goto internal_error_trails;
        for (j = 0u; j < group->region_count; ++j) {
            char *region_id = json_escape(group->region_ids[j]);
            written = region_id && mobile_response_appendf(
                &builder, "%s\"%s\"", j ? "," : "", region_id);
            free(region_id);
            if (!written) goto internal_error_trails;
        }
        if (!mobile_response_appendf(&builder, "],\"sources\":["))
            goto internal_error_trails;
        for (j = 0u; j < group->source_count; ++j) {
            const memoria_structural_trail_source *source = &group->sources[j];
            char *source_id = json_escape(source->source_id);
            char *source_hierarchy = json_escape(source->hierarchy_id);
            written = source_id && source_hierarchy && mobile_response_appendf(
                &builder, "%s{\"source_id\":\"%s\",\"hierarchy_id\":\"%s\","
                "\"sequence\":%lu}", j ? "," : "", source_id,
                source_hierarchy, source->sequence);
            free(source_id); free(source_hierarchy);
            if (!written) goto internal_error_trails;
        }
        if (!mobile_response_appendf(&builder,
                "],\"sources_truncated\":%s}",
                group->occurrences > group->source_count ? "true" : "false"))
            goto internal_error_trails;
    }
    if (!mobile_response_appendf(&builder, "]}")) goto internal_error_trails;
    status = set_response(out, builder.data, MEMORIA_MOBILE_UNRESOLVED);
    goto done;
internal_error_trails:
    status = MEMORIA_MOBILE_INTERNAL_ERROR;
done:
    free(builder.data);
    memoria_structural_text_trail_recurrences_free(groups, count);
    free(query);
    free(request);
    return status;
}

memoria_mobile_status memoria_mobile_probe_structural_continuations_json(
    memoria_mobile_handle *h,
    memoria_mobile_buffer req,
    memoria_mobile_buffer *out
) {
    char *request = NULL, *query = NULL;
    memoria_structural_continuation_witness *witnesses = NULL;
    mobile_response_builder builder = {0};
    size_t count = 0u, distinct = 0u, offset, end, i;
    size_t user = 0u, repeated = 0u, blocked = 0u, terminal = 0u, ambiguous = 0u;
    long requested_offset, requested_limit;
    memoria_mobile_status status = MEMORIA_MOBILE_INVALID_ARGUMENT;
    if (!h || !h->structural_text_runtime || !req.data || !req.size || !out)
        return status;
    out->data = NULL;
    out->size = 0u;
    request = buffer_to_string(req);
    if (!request) return MEMORIA_MOBILE_INTERNAL_ERROR;
    query = json_string(request, "query");
    requested_offset = json_long(request, "offset", 0);
    requested_limit = json_long(request, "limit", 16);
    if (!query || !query[0] || requested_offset < 0 ||
        requested_limit < 1 || requested_limit > 64) goto done_continuations;
    if (!memoria_structural_text_runtime_continuations(
            h->structural_text_runtime, query, &witnesses, &count, &distinct)) {
        status = MEMORIA_MOBILE_INTERNAL_ERROR;
        goto done_continuations;
    }
    for (i = 0u; i < count; ++i) {
        switch (witnesses[i].kind) {
        case MEMORIA_STRUCTURAL_CONTINUATION_USER: ++user; break;
        case MEMORIA_STRUCTURAL_CONTINUATION_REPEAT_ECHO: ++repeated; break;
        case MEMORIA_STRUCTURAL_CONTINUATION_BLOCKED: ++blocked; break;
        case MEMORIA_STRUCTURAL_CONTINUATION_TERMINAL: ++terminal; break;
        case MEMORIA_STRUCTURAL_CONTINUATION_AMBIGUOUS_ORDER: ++ambiguous; break;
        }
    }
    offset = (size_t)requested_offset < count ? (size_t)requested_offset : count;
    end = count - offset < (size_t)requested_limit ?
        count : offset + (size_t)requested_limit;
    if (!mobile_response_appendf(&builder,
            "{\"status\":\"%s\",\"qualified\":false,"
            "\"occurrence_local\":true,\"trajectory_used\":false,"
            "\"query_echo_occurrences\":%zu,"
            "\"user_continuation_occurrences\":%zu,"
            "\"distinct_continuation_trails\":%zu,"
            "\"competing_continuations\":%s,"
            "\"repeat_echo_occurrences\":%zu,"
            "\"blocked_occurrences\":%zu,"
            "\"terminal_occurrences\":%zu,"
            "\"ambiguous_order_occurrences\":%zu,"
            "\"page\":{\"offset\":%zu,\"returned\":%zu,\"next_offset\":",
            user ? "CANDIDATES" : "UNRESOLVED", count, user, distinct,
            distinct > 1u ? "true" : "false", repeated, blocked, terminal,
            ambiguous, offset, end - offset))
        goto internal_error_continuations;
    if (end < count) {
        if (!mobile_response_appendf(&builder, "%zu", end))
            goto internal_error_continuations;
    } else if (!mobile_response_appendf(&builder, "null"))
        goto internal_error_continuations;
    if (!mobile_response_appendf(&builder, "},\"witnesses\":["))
        goto internal_error_continuations;
    for (i = offset; i < end; ++i) {
        const memoria_structural_continuation_witness *item = &witnesses[i];
        const char *kind = "TERMINAL";
        char *hierarchy = json_escape(item->hierarchy_id);
        char *echo = json_escape(item->echo_source_id);
        int written;
        switch (item->kind) {
        case MEMORIA_STRUCTURAL_CONTINUATION_USER: kind = "USER_CONTINUATION"; break;
        case MEMORIA_STRUCTURAL_CONTINUATION_REPEAT_ECHO: kind = "REPEAT_ECHO"; break;
        case MEMORIA_STRUCTURAL_CONTINUATION_BLOCKED: kind = "BLOCKED"; break;
        case MEMORIA_STRUCTURAL_CONTINUATION_AMBIGUOUS_ORDER:
            kind = "AMBIGUOUS_ORDER"; break;
        case MEMORIA_STRUCTURAL_CONTINUATION_TERMINAL: break;
        }
        written = hierarchy && echo && mobile_response_appendf(&builder,
            "%s{\"hierarchy_id\":\"%s\",\"echo_source_id\":\"%s\","
            "\"echo_sequence\":%lu,\"kind\":\"%s\",\"next\":",
            i == offset ? "" : ",", hierarchy, echo, item->echo_sequence, kind);
        free(hierarchy); free(echo);
        if (!written) goto internal_error_continuations;
        if (item->next_source_id) {
            char *next_id = json_escape(item->next_source_id);
            char *next_kind = json_escape(item->next_source_kind);
            char *next_text = item->next_text ? json_escape(item->next_text) : NULL;
            written = next_id && next_kind &&
                (!item->next_text || next_text) && mobile_response_appendf(
                    &builder,
                    "{\"source_id\":\"%s\",\"source_kind\":\"%s\","
                    "\"sequence\":%lu,\"text\":",
                    next_id, next_kind, item->next_sequence);
            if (written) written = next_text ?
                mobile_response_appendf(&builder, "\"%s\"", next_text) :
                mobile_response_appendf(&builder, "null");
            if (written) written = item->kind == MEMORIA_STRUCTURAL_CONTINUATION_USER ?
                mobile_response_appendf(&builder,
                    ",\"trail_address\":\"%s\"}", item->next_trail_address) :
                mobile_response_appendf(&builder, ",\"trail_address\":null}");
            free(next_id); free(next_kind); free(next_text);
        } else {
            written = mobile_response_appendf(&builder, "null");
        }
        if (!written || !mobile_response_appendf(&builder, "}"))
            goto internal_error_continuations;
    }
    if (!mobile_response_appendf(&builder, "]}"))
        goto internal_error_continuations;
    status = set_response(out, builder.data, MEMORIA_MOBILE_UNRESOLVED);
    goto done_continuations;
internal_error_continuations:
    status = MEMORIA_MOBILE_INTERNAL_ERROR;
done_continuations:
    free(builder.data);
    free(witnesses);
    free(query);
    free(request);
    return status;
}

memoria_mobile_status memoria_mobile_probe_structural_linked_replies_json(
    memoria_mobile_handle *h,
    memoria_mobile_buffer req,
    memoria_mobile_buffer *out
) {
    char *request = NULL, *query = NULL;
    memoria_structural_reply_witness *witnesses = NULL;
    mobile_response_builder builder = {0};
    size_t count = 0u, distinct = 0u, embedded = 0u, repeated = 0u;
    size_t offset, end, i;
    long requested_offset, requested_limit;
    memoria_mobile_status status = MEMORIA_MOBILE_INVALID_ARGUMENT;
    if (!h || !h->structural_text_runtime || !req.data || !req.size || !out)
        return status;
    out->data = NULL;
    out->size = 0u;
    request = buffer_to_string(req);
    if (!request) return MEMORIA_MOBILE_INTERNAL_ERROR;
    query = json_string(request, "query");
    requested_offset = json_long(request, "offset", 0);
    requested_limit = json_long(request, "limit", 16);
    if (!query || !query[0] || requested_offset < 0 ||
        requested_limit < 1 || requested_limit > 64) goto done_linked_replies;
    if (!memoria_structural_text_runtime_linked_replies(
            h->structural_text_runtime, query, &witnesses, &count, &distinct)) {
        status = MEMORIA_MOBILE_INTERNAL_ERROR;
        goto done_linked_replies;
    }
    for (i = 0u; i < count; ++i) {
        embedded += witnesses[i].embedded_question != 0;
        repeated += witnesses[i].repeats_query != 0;
    }
    offset = (size_t)requested_offset < count ? (size_t)requested_offset : count;
    end = count - offset < (size_t)requested_limit ?
        count : offset + (size_t)requested_limit;
    if (!mobile_response_appendf(&builder,
            "{\"status\":\"%s\",\"qualified\":false,"
            "\"relation\":\"reply_to\",\"trajectory_used\":false,"
            "\"selection_used\":false,"
            "\"query_match\":\"complete_ordered_trail\","
            "\"explicit_reply_occurrences\":%zu,"
            "\"distinct_reply_trails\":%zu,"
            "\"competing_reply_trails\":%s,"
            "\"embedded_question_links\":%zu,"
            "\"repeat_question_links\":%zu,"
            "\"page\":{\"offset\":%zu,\"returned\":%zu,\"next_offset\":",
            distinct ? "CANDIDATES" : "UNRESOLVED", count, distinct,
            distinct > 1u ? "true" : "false", embedded, repeated,
            offset, end - offset)) goto internal_error_linked_replies;
    if (end < count) {
        if (!mobile_response_appendf(&builder, "%zu", end))
            goto internal_error_linked_replies;
    } else if (!mobile_response_appendf(&builder, "null"))
        goto internal_error_linked_replies;
    if (!mobile_response_appendf(&builder, "},\"witnesses\":["))
        goto internal_error_linked_replies;
    for (i = offset; i < end; ++i) {
        const memoria_structural_reply_witness *item = &witnesses[i];
        char *hierarchy = json_escape(item->hierarchy_id);
        char *question = json_escape(item->question_source_id);
        char *question_kind = json_escape(item->question_source_kind);
        char *reply = json_escape(item->reply_source_id);
        char *kind = json_escape(item->reply_source_kind);
        char *reply_text = json_escape(item->reply_text);
        int written = hierarchy && question && question_kind && reply && kind &&
            reply_text &&
            mobile_response_appendf(&builder,
                "%s{\"hierarchy_id\":\"%s\","
                "\"question\":{\"source_id\":\"%s\","
                "\"source_kind\":\"%s\",\"sequence\":%lu,"
                "\"match\":\"%s\"},"
                "\"reply\":{\"source_id\":\"%s\","
                "\"source_kind\":\"%s\",\"sequence\":%lu,"
                "\"text\":\"%s\",\"trail_address\":\"%s\","
                "\"repeats_query\":%s,\"group_index\":",
                i == offset ? "" : ",", hierarchy, question, question_kind,
                item->question_sequence,
                item->embedded_question ? "EMBEDDED" : "EXACT",
                reply, kind, item->reply_sequence, reply_text,
                item->reply_trail_address,
                item->repeats_query ? "true" : "false");
        if (written) written = item->repeats_query ?
            mobile_response_appendf(&builder, "null}}") :
            mobile_response_appendf(&builder, "%zu}}", item->reply_group_index);
        free(hierarchy); free(question); free(question_kind);
        free(reply); free(kind); free(reply_text);
        if (!written) goto internal_error_linked_replies;
    }
    if (!mobile_response_appendf(&builder, "]}"))
        goto internal_error_linked_replies;
    status = set_response(out, builder.data, MEMORIA_MOBILE_UNRESOLVED);
    goto done_linked_replies;
internal_error_linked_replies:
    status = MEMORIA_MOBILE_INTERNAL_ERROR;
done_linked_replies:
    free(builder.data);
    free(witnesses);
    free(query);
    free(request);
    return status;
}

static int concept_catalog_parse_number(const char **cursor, size_t *remaining, size_t *value) {
    size_t v = 0, digits = 0;
    const char *p;
    if (!cursor || !*cursor || !remaining || !value) return 0;
    p = *cursor;
    while (*remaining && *p >= '0' && *p <= '9') {
        if (v > ((size_t)-1 - (size_t)(*p - '0')) / 10u) return 0;
        v = v * 10u + (size_t)(*p - '0');
        ++p; --(*remaining); ++digits;
    }
    if (!digits || !*remaining || *p != ':') return 0;
    ++p; --(*remaining);
    *cursor = p;
    *value = v;
    return 1;
}

static int concept_catalog_parse_field(const char **cursor, size_t *remaining, char *dst, size_t cap) {
    size_t n;
    if (!concept_catalog_parse_number(cursor, remaining, &n) || n >= cap || n > *remaining) return 0;
    memcpy(dst, *cursor, n);
    dst[n] = 0;
    *cursor += n;
    *remaining -= n;
    return 1;
}

static int concept_catalog_decode_row(const char *wire, memoria_concept_state_row *row) {
    const char *cursor = wire;
    size_t remaining, count, i;
    if (!wire || !row) return 0;
    remaining = strlen(wire);
    memset(row, 0, sizeof(*row));
    if (!concept_catalog_parse_field(&cursor, &remaining, row->concept_id, sizeof(row->concept_id)) ||
        !concept_catalog_parse_field(&cursor, &remaining, row->namespace_name, sizeof(row->namespace_name)) ||
        !concept_catalog_parse_field(&cursor, &remaining, row->canonical, sizeof(row->canonical)) ||
        !concept_catalog_parse_field(&cursor, &remaining, row->sense_key, sizeof(row->sense_key)) ||
        !concept_catalog_parse_number(&cursor, &remaining, &count) || count > MEMORIA_CONCEPT_STATE_MAX_ALIASES_PER_CONCEPT) return 0;
    row->alias_count = count;
    for (i = 0; i < count; ++i)
        if (!concept_catalog_parse_field(&cursor, &remaining, row->aliases[i], sizeof(row->aliases[i]))) return 0;
    if (!concept_catalog_parse_number(&cursor, &remaining, &count) || count > MEMORIA_CONCEPT_MAX_CUES) return 0;
    row->context_cue_count = count;
    for (i = 0; i < count; ++i)
        if (!concept_catalog_parse_field(&cursor, &remaining, row->context_cues[i], sizeof(row->context_cues[i]))) return 0;
    return remaining == 0;
}

memoria_mobile_status memoria_mobile_apply_concept_catalog_json(
    memoria_mobile_handle *h,
    memoria_mobile_buffer request_json,
    memoria_mobile_buffer *response_json
) {
    char *json = NULL;
    char *fingerprint = NULL;
    char *wire_rows[MEMORIA_CONCEPT_MAX_CONCEPTS] = {0};
    memoria_concept_state_row *rows = NULL;
    size_t row_count = 0, i;
    long schema, expected_count;
    int changed = 0;
    memoria_mobile_status status = MEMORIA_MOBILE_INVALID_ARGUMENT;
    if (!h || !h->concept_runtime || !response_json) return MEMORIA_MOBILE_INVALID_ARGUMENT;
    response_json->data = NULL; response_json->size = 0;
    json = buffer_to_string(request_json);
    if (!json) goto done;
    schema = json_long(json, "schema", -1);
    expected_count = json_long(json, "concept_count", -1);
    fingerprint = json_string(json, "fingerprint");
    if (schema != 1 || expected_count < 0 || expected_count > (long)MEMORIA_CONCEPT_MAX_CONCEPTS ||
        !fingerprint || strlen(fingerprint) != 71u || strncmp(fingerprint, "sha256:", 7u) != 0 ||
        !strstr(json, "\"rows\"")) goto done;
    row_count = json_string_array(json, "rows", wire_rows, MEMORIA_CONCEPT_MAX_CONCEPTS);
    if ((long)row_count != expected_count) goto done;
    if (row_count) {
        rows = (memoria_concept_state_row *)calloc(row_count, sizeof(*rows));
        if (!rows) { status = MEMORIA_MOBILE_INTERNAL_ERROR; goto done; }
        for (i = 0; i < row_count; ++i)
            if (!concept_catalog_decode_row(wire_rows[i], &rows[i])) goto done;
    }
    if (!memoria_concept_runtime_apply_catalog(h->concept_runtime, rows, row_count, fingerprint, &changed)) {
        status = MEMORIA_MOBILE_PERSISTENCE_ERROR;
        goto done;
    }
    status = set_responsef(
        response_json,
        MEMORIA_MOBILE_OK,
        "{\"status\":\"OK\",\"changed\":%s,\"concept_count\":%zu,\"fingerprint\":\"%s\"}",
        changed ? "true" : "false", row_count, fingerprint
    );
done:
    free(rows);
    free_string_array(wire_rows, row_count);
    free(fingerprint);
    free(json);
    return status;
}

memoria_mobile_status memoria_mobile_format_json(
    memoria_mobile_handle *h,
    memoria_mobile_buffer request_json,
    memoria_mobile_buffer *response_json
) {
    char *json = NULL, *confirm = NULL;
    size_t i, removed_turns, removed_episodes, removed_records = 0;
    unsigned long long bdr_sequence = 0;
    memoria_mobile_status status = MEMORIA_MOBILE_INVALID_ARGUMENT;
    if (!h || !request_json.data || !request_json.size || !response_json)
        return MEMORIA_MOBILE_INVALID_ARGUMENT;
    response_json->data = NULL;
    response_json->size = 0;

    json = buffer_to_string(request_json);
    if (!json) return MEMORIA_MOBILE_INTERNAL_ERROR;
    confirm = json_string(json, "confirm");
    if (!confirm || strcmp(confirm, "FORMATAR") != 0) goto done;

    removed_turns = h->turn_count;
    removed_episodes = h->episode_count;
    if (!memoria_persistence_reset(h->persistence, &removed_records, &bdr_sequence)) {
        status = MEMORIA_MOBILE_PERSISTENCE_ERROR;
        goto done;
    }

    temporal_history_clear(&h->temporal_history);
    for (i = 0; i < h->turn_count; ++i) free_turn(&h->turns[i]);
    for (i = 0; i < h->episode_count; ++i) free_episode(&h->episodes[i]);
    h->turn_count = 0;
    h->episode_count = 0;
    h->sequence = 0;

    free(h->semantic_sources);
    h->semantic_sources = NULL;
    h->semantic_capacity = 0;
    free(h->memory_index);
    h->memory_index = NULL;
    h->memory_index_capacity = 0;
    h->memory_index_count = 0;

    memoria_concept_runtime_close(h->concept_runtime);
    h->concept_runtime = NULL;
    memoria_structural_text_runtime_close(h->structural_text_runtime);
    h->structural_text_runtime = NULL;
    if (!memoria_concept_runtime_open_shared(
            memoria_persistence_bdr_handle(h->persistence),
            h->organization_id,
            &h->concept_runtime) ||
        !memoria_structural_text_runtime_open_shared(
            memoria_persistence_bdr_handle(h->persistence),
            h->organization_id,
            STRUCTURAL_MAX_WITHIN_DISTANCE,
            STRUCTURAL_MAX_EVENT_LAG,
            STRUCTURAL_FORGETTING_RATE,
            &h->structural_text_runtime)) {
        status = MEMORIA_MOBILE_PERSISTENCE_ERROR;
        goto done;
    }

    status = set_responsef(
        response_json,
        MEMORIA_MOBILE_OK,
        "{\"status\":\"OK\",\"removed_turns\":%zu,\"removed_episodes\":%zu,"
        "\"removed_records\":%zu,\"bdr_sequence\":%llu,\"wal_preserved\":true}",
        removed_turns, removed_episodes, removed_records, bdr_sequence
    );
done:
    free(confirm);
    free(json);
    return status;
}

memoria_mobile_status memoria_mobile_flush(memoria_mobile_handle *h) {
    if (!h) return MEMORIA_MOBILE_INVALID_ARGUMENT;
    return memoria_persistence_sync(h->persistence) &&
           memoria_concept_runtime_sync(h->concept_runtime) &&
           memoria_structural_text_runtime_sync(h->structural_text_runtime)
        ? MEMORIA_MOBILE_OK : MEMORIA_MOBILE_PERSISTENCE_ERROR;
}

void memoria_mobile_free_buffer(memoria_mobile_buffer b) { free((void *)b.data); }

void memoria_mobile_close(memoria_mobile_handle *h) {
    size_t i;
    if (!h) return;
    temporal_history_clear(&h->temporal_history);
    for (i = 0; i < h->turn_count; ++i) free_turn(&h->turns[i]);
    for (i = 0; i < h->episode_count; ++i) free_episode(&h->episodes[i]);
    memoria_concept_runtime_close(h->concept_runtime);
    memoria_structural_text_runtime_close(h->structural_text_runtime);
    memoria_persistence_close(h->persistence);
    free(h->turns);
    free(h->episodes);
    free(h->semantic_sources);
    free(h->memory_index);
    free(h->data_dir);
    free(h->organization_id);
    free(h);
}
