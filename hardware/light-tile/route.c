/* Small two-layer maze router for the connections make_board.py does not lay itself.
 *
 * Reads the obstacle file written by "make_board.py --dump", writes routes.txt.
 * Nets may first overlap at a cost; the cost rises until no overlap is left (PathFinder).
 * Ground pads only need a via to the ground copper on the other side, if there is one.
 *
 * cc -O2 -o route route.c -lm && ./route obstacles.txt routes.txt [seed] [ground layer, 0 = front, 1 = back, -1 = no vias]
 */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define G 0.1                        /* grid, mm */
#define N 1001
#define CELLS (N * N)
#define CLEAR 0.162                /* 0.15 plus what a diagonal step can cut off a corner */
#define MAXN 400
enum { T, S, W, V, KINDS };          /* thin track, 0.3 mm, 0.4 mm, via */
static const double half[KINDS] = {0.075, 0.15, 0.2, 0.25};

static int16_t *own[KINDS][2];       /* 0 free, >0 one net, -1 blocked for all */
static uint8_t *cnt[KINDS][2];       /* routed nets that forbid this cell */
static int32_t *obj[2];              /* cluster + 1 whose copper covers the cell */
static float *hist[2];
static char name[MAXN][64];
static int nnames = 1, gl;

static int id(const char *s) {
    if (!strcmp(s, "*")) return -1;
    for (int i = 1; i < nnames; i++) if (!strcmp(name[i], s)) return i;
    strcpy(name[nnames], s);
    return nnames++;
}

static void fill(const double *p, int n, void (*f)(int, void *), void *u) {
    double y0 = 1e9, y1 = -1e9;
    for (int i = 0; i < n; i++) { y0 = fmin(y0, p[2*i+1]); y1 = fmax(y1, p[2*i+1]); }
    int a = (int)fmax(0, ceil(y0 / G - 1e-6)), b = (int)fmin(N - 1, floor(y1 / G + 1e-6));
    for (int y = a; y <= b; y++) {
        double xs[256], Y = y * G + 1e-7; int k = 0;
        for (int i = 0, j = n - 1; i < n; j = i++) {
            double ya = p[2*i+1], yb = p[2*j+1];
            if ((ya > Y) != (yb > Y) && k < 256) xs[k++] = p[2*i] + (Y - ya) / (yb - ya) * (p[2*j] - p[2*i]);
        }
        for (int i = 1; i < k; i++) for (int j = i; j && xs[j] < xs[j-1]; j--) { double t = xs[j]; xs[j] = xs[j-1]; xs[j-1] = t; }
        for (int i = 0; i + 1 < k; i += 2)
            for (int x = (int)fmax(0, ceil(xs[i] / G - 1e-6)); x <= N - 1 && x * G <= xs[i+1] + 1e-6; x++) f(y * N + x, u);
    }
}
struct mark { int16_t *o; int net; };
static void mark_own(int c, void *u) { struct mark *m = u; int16_t v = m->o[c]; m->o[c] = (v == 0 || v == m->net) ? m->net : -1; }
struct mobj { int32_t *o; int cl; };
static void mark_obj(int c, void *u) { struct mobj *m = u; m->o[c] = m->cl; }

/* ---- routing units ---- */
typedef struct { int c; uint8_t l, w; } Step;             /* w: width class; V = via here */
typedef struct { int net, wide, ncl, cl[80], gnd, n, bad; Step *s; int *brk; int nb; } Unit;
static Unit unit[300];
static int nunits;
static int clnet[4000], clthru[4000], ncl;

static void stamp(Unit *u, int d) {
    static uint8_t *seen; static int *list; int nl;
    if (!seen) { seen = calloc(CELLS, 1); list = malloc(sizeof(int) * CELLS); }
    for (int l = 0; l < 2; l++) for (int k = 0; k < KINDS; k++) {
        nl = 0;
        for (int i = 0; i < u->n; i++) {
            Step s = u->s[i];
            if (s.w != V && s.l != l) continue;
            double r = half[s.w] + CLEAR + half[k]; int R = (int)ceil(r / G - 1e-6);
            int cy = s.c / N, cx = s.c % N;
            for (int y = -R; y <= R; y++) for (int x = -R; x <= R; x++) {
                if ((x*x + y*y) * G * G >= r * r - 1e-6) continue;
                int X = cx + x, Y = cy + y;
                if (X < 0 || Y < 0 || X >= N || Y >= N) continue;
                int c = Y * N + X;
                if (!seen[c]) { seen[c] = 1; list[nl++] = c; }
            }
        }
        for (int i = 0; i < nl; i++) { cnt[k][l][list[i]] += d; seen[list[i]] = 0; }
    }
}

typedef struct { float d; int s; } H;
static H *heap; static int hn;
static void push(float d, int s) { int i = hn++; while (i && heap[(i-1)/2].d > d) { heap[i] = heap[(i-1)/2]; i = (i-1)/2; } heap[i] = (H){d, s}; }
static H pop(void) { H r = heap[0], x = heap[--hn]; int i = 0; for (;;) { int c = 2*i+1; if (c >= hn) break; if (c+1 < hn && heap[c+1].d < heap[c].d) c++; if (heap[c].d >= x.d) break; heap[i] = heap[c]; i = c; } heap[i] = x; return r; }

static float *dist; static int32_t *prev;
static int ok(int k, int l, int c, int net) { int v = own[k][l][c]; return v == 0 || v == net; }

static int route(Unit *u, double pen) {
    static const int dx[] = {1,1,0,-1,-1,-1,0,1}, dy[] = {0,1,1,1,0,-1,-1,-1};
    int done[80] = {0}, left = u->gnd ? 1 : u->ncl - 1;
    u->n = u->nb = 0; done[0] = 1;
    int cap = 20000; u->s = realloc(u->s, cap * sizeof(Step)); u->brk = realloc(u->brk, 200 * sizeof(int));
    int wk = u->wide;
    while (left) {
        for (int i = 0; i < 2 * CELLS; i++) { dist[i] = 1e18f; prev[i] = -1; }
        hn = 0;
        for (int l = 0; l < 2; l++) for (int c = 0; c < CELLS; c++) if (obj[l][c]) for (int i = 0; i < u->ncl; i++)
            if (done[i] && obj[l][c] == u->cl[i] + 1 && ok(T, l, c, u->net)) { dist[l*CELLS+c] = 0; push(0, l*CELLS+c); }
        for (int i = 0; i < u->n; i++) { int s = u->s[i].l * CELLS + u->s[i].c; if (dist[s] > 0) { dist[s] = 0; push(0, s); } }
        int goal = -1, gc = -1;
        while (hn) {
            H h = pop(); int s = h.s, l = s / CELLS, c = s % CELLS;
            if (h.d > dist[s]) continue;
            if (u->gnd) { if (l == gl && h.d > 0) { goal = s; break; } }
            else if (obj[l][c]) { for (int i = 0; i < u->ncl; i++) if (!done[i] && obj[l][c] == u->cl[i] + 1) { goal = s; gc = i; } if (goal >= 0) break; }
            int x = c % N, y = c / N;
            for (int k = 0; k < 8; k++) {
                int X = x + dx[k], Y = y + dy[k];
                if (X < 1 || Y < 1 || X >= N - 1 || Y >= N - 1) continue;
                int c2 = Y * N + X, s2 = l * CELLS + c2;
                if (!ok(T, l, c2, u->net)) continue;
                float w = (k & 1) ? 1.4142f : 1.f, m = l ? 1.f : 1.4f;
                if (wk != T && !ok(wk, l, c2, u->net)) m += 4.f;
                m += hist[l][c2] + pen * cnt[T][l][c2];
                if (wk != T && !cnt[T][l][c2] && cnt[wk][l][c2]) m += 4.f;
                if (prev[s] >= 0 && prev[s] / CELLS == l) { int q = c - prev[s] % CELLS; if (q != c2 - c) m += .3f; }
                float d = h.d + w * m;
                if (d < dist[s2]) { dist[s2] = d; prev[s2] = s; push(d, s2); }
            }
            if (ok(V, 0, c, u->net) && ok(V, 1, c, u->net)) {
                int s2 = (1 - l) * CELLS + c;
                float d = h.d + 18.f + pen * (cnt[V][0][c] + cnt[V][1][c]) * 3 + hist[0][c] + hist[1][c];
                if (d < dist[s2]) { dist[s2] = d; prev[s2] = s; push(d, s2); }
            }
        }
        if (goal < 0) { printf("  no path: %s\n", name[u->net]); u->bad = 1; return 0; }
        u->brk[u->nb++] = u->n;
        for (int s = goal; s >= 0; s = prev[s]) {
            int l = s / CELLS, c = s % CELLS;
            if (u->n + 3 > cap) { cap *= 2; u->s = realloc(u->s, cap * sizeof(Step)); }
            int w = T;
            if (wk != T && ok(wk, l, c, u->net) && !cnt[wk][l][c]) w = wk;
            u->s[u->n++] = (Step){c, l, w};
            if (prev[s] >= 0 && prev[s] / CELLS != l) u->s[u->n++] = (Step){c, l, V};
        }
        if (!u->gnd) done[gc] = 1;
        left--;
    }
    return 1;
}

static int conflicts(Unit *u) {
    int n = 0;
    for (int i = 0; i < u->n; i++) {
        Step s = u->s[i];
        if (s.w == V) n += cnt[V][0][s.c] || cnt[V][1][s.c]; else n += cnt[s.w][s.l][s.c] > 0;
    }
    return n;
}

int main(int ac, char **av) {
    if (ac < 3) return 1;
    gl = ac > 4 ? atoi(av[4]) : 0;
    srand(ac > 3 ? atoi(av[3]) : 1);                         /* try other seeds if it gets stuck */
    for (int l = 0; l < 2; l++) {
        for (int k = 0; k < KINDS; k++) { own[k][l] = calloc(CELLS, 2); cnt[k][l] = calloc(CELLS, 1); }
        obj[l] = calloc(CELLS, 4); hist[l] = calloc(CELLS, 4);
    }
    dist = malloc(sizeof(float) * 2 * CELLS); prev = malloc(4L * 2 * CELLS); heap = malloc(sizeof(H) * 40L * CELLS);
    FILE *f = fopen(av[1], "r"); char kind[4], nm[64]; int l, cl, n; static double p[40000];
    while (fscanf(f, "%3s %d %63s %d %d", kind, &l, nm, &cl, &n) == 5) {
        for (int i = 0; i < 2 * n; i++) if (fscanf(f, "%lf", p + i) != 1) return 1;
        int net = id(nm);
        if (kind[0] == 'o') {
            struct mobj m = {obj[l], cl + 1}; fill(p, n, mark_obj, &m);
            if (cl >= ncl) ncl = cl + 1;
            clnet[cl] = net; if (l == gl) clthru[cl] = 1;
        } else {
            int k = kind[0] == 't' ? T : kind[0] == 's' ? S : kind[0] == 'w' ? W : V;
            struct mark m = {own[k][l], net}; fill(p, n, mark_own, &m);
        }
    }
    fclose(f);
    for (int i = 1; i < nnames; i++) {
        if (!strncmp(name[i], "unconnected", 11)) continue;
        int gnd = gl >= 0 && !strcmp(name[i], "GND"); Unit u = {.net = i, .gnd = gnd};
        u.wide = !strcmp(name[i], "+5V") ? W : !strcmp(name[i], "+3V3") || !strncmp(name[i], "/SW", 3) ? S : T;
        for (int c = 0; c < ncl; c++) if (clnet[c] == i) {
            if (gnd) { if (!clthru[c]) { u.ncl = 1; u.cl[0] = c; unit[nunits++] = u; } }
            else u.cl[u.ncl++] = c;
        }
        if (!gnd && u.ncl > 1) unit[nunits++] = u;
    }
    printf("%d nets to route\n", nunits);
    double pen = 2; int bad = 1;
    for (int it = 0; it < 80 && bad; it++, pen = fmin(pen * 1.35, 60)) {
        int all = it % 8 == 7;                               /* now and then every net makes way */
        for (int i = nunits - 1; i > 0; i--) { int j = rand() % (i + 1); Unit t = unit[i]; unit[i] = unit[j]; unit[j] = t; }
        if (all) for (int l = 0; l < 2; l++) for (int c = 0; c < CELLS; c++) hist[l][c] *= 0.3f;
        bad = 0; int nc = 0, nr = 0;
        for (int i = 0; i < nunits; i++) {
            Unit *u = unit + i;
            if (it) { stamp(u, -1); if (!all && !conflicts(u)) { stamp(u, 1); continue; } }
            route(u, pen); nr++;
            int c = conflicts(u); nc += c;
            if (c || u->bad) bad = 1;
            for (int j = 0; j < u->n; j++) { Step s = u->s[j]; if (cnt[T][s.l][s.c] || (s.w == V && (cnt[V][0][s.c] || cnt[V][1][s.c]))) hist[s.l][s.c] += 1.f; }
            stamp(u, 1);
            if (u->bad) { printf("stuck\n"); return 2; }
        }
        for (int i = 0; i < nunits; i++) { stamp(unit + i, -1); if (conflicts(unit + i)) bad = 1; stamp(unit + i, 1); }
        if (it % 5 == 4) for (int i = 0; i < nunits; i++) {     /* where nets still compete */
            Unit *u = unit + i; stamp(u, -1);
            for (int j = 0; j < u->n; j++) { Step s = u->s[j]; if (cnt[T][s.l][s.c]) { printf("  %s near %.1f %.1f %c\n", name[u->net], s.c % N * G, s.c / N * G, s.l ? 'B' : 'F'); break; } }
            stamp(u, 1);
        }
        printf("pass %d: rerouted %d, overlaps %d\n", it, nr, nc); fflush(stdout);
    }
    if (bad) { printf("FAILED: overlaps left\n"); return 1; }
    f = fopen(av[2], "w");
    for (int i = 0; i < nunits; i++) {
        Unit *u = unit + i;
        for (int b = 0; b < u->nb; b++) {
            int e = b + 1 < u->nb ? u->brk[b+1] : u->n, a = u->brk[b];
            for (int j = a; j < e; j++) if (u->s[j].w == V) fprintf(f, "V %s %.2f %.2f\n", name[u->net], u->s[j].c % N * G, u->s[j].c / N * G);
            int st = -1, last = -1, dir = 0, w = 0;
            for (int j = a; j <= e; j++) {
                int end = j == e || u->s[j].w == V;
                if (!end && st >= 0) { int d = u->s[j].c - u->s[last].c; if (last == st) { dir = d; w = u->s[j].w < u->s[st].w ? u->s[j].w : u->s[st].w; last = j; continue; }
                    if (d == dir && u->s[j].w == u->s[last].w && w == u->s[j].w) { last = j; continue; } }
                if (st >= 0 && last != st) fprintf(f, "T %s %c %.2f %.2f %.2f %.2f %.2f\n", name[u->net], u->s[st].l ? 'B' : 'F', 2 * half[w],
                        u->s[st].c % N * G, u->s[st].c / N * G, u->s[last].c % N * G, u->s[last].c / N * G);
                if (end) { st = last = -1; continue; }
                if (st < 0) { st = last = j; continue; }
                st = last; last = j; dir = u->s[j].c - u->s[st].c; w = u->s[j].w < u->s[st].w ? u->s[j].w : u->s[st].w;
            }
        }
    }
    fclose(f);
    printf("routed\n");
    return 0;
}
