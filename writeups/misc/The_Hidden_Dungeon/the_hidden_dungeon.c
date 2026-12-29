/*
 * The Hidden Dungeon - terrain search (built and run by the_hidden_dungeon.py)
 *
 * Finds where a W x H grid of sea-floor slopes occurs in a Minecraft world.
 * One cell is 4x4 blocks, the resolution of Chunkbase's terrain shading.
 *
 *   search <seed> <template> <r0> <r1>   search square rings r0..r1 (1024-block tiles)
 *   search <seed> dump <x> <z>           print the slopes of the window at block x,z
 */
#include "terrainnoise.c"
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <unistd.h>

#ifndef W
#define W 29
#define H 48
#endif

#define STEP 8            /* coarse grid: one height sample every 8 cells */
#define TILE 256          /* cells per tile (1024 blocks)                 */
#define GX (TILE / STEP + 10)
#define COARSE_LIMIT 0.22f
#define THREADS 16

static TerrainNoise tn;
static float slope[H][W], mask[H][W];
static int (*tiles)[2];
static long ntiles, next_tile;
static volatile int found;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;

/* Sea-floor height at a cell: walk the density column until it turns solid. */
static float height(int cx, int cz)
{
    float np[4];
    sampleNoiseParameters(&tn.g.bn, cx, cz, np);
    int x = cx * 4, z = cz * 4;
    double depth  = getSpline(tn.g.bn.sp, np) - 0.50375f;
    double factor = getSpline(tn.factorSpline, np);
    double jag    = getSpline(tn.jaggednessSpline, np);
    if (jag != 0) {
        double n = sampleDoublePerlin(&tn.noises[OTP_JAGGED], x * 1500.0, 0, z * 1500.0);
        jag *= n >= 0 ? n : n / 2;
    }
    int y = ((int)floor((128 + (depth + jag) * 128) / 8) + 2) * 8;
    if (y > 96) y = 96;
    if (y < 0) y = 0;
    double d = sampleSlopedCheese(&tn, x, y, z, depth, factor, jag);
    if (d > 0) {
        for (; y <= 120; y += 8) {
            double up = sampleSlopedCheese(&tn, x, y + 8, z, depth, factor, jag);
            if (up <= 0) return y + 8 * d / (d - up);
            d = up;
        }
        return y;
    }
    for (y -= 8; y >= -24; y -= 8) {
        double low = sampleSlopedCheese(&tn, x, y, z, depth, factor, jag);
        if (low > 0) return y + 8 * low / (low - d);
        d = low;
    }
    return -24;
}

/* The shading is (east - west) + (south - north), using whole-block heights. */
static void window_slopes(int cx, int cz, int w, int h, float *out)
{
    float *t = malloc(sizeof(float) * (w + 2) * (h + 2));
    for (int j = 0; j < h + 2; j++)
        for (int i = 0; i < w + 2; i++)
            t[j * (w + 2) + i] = floorf(height(cx - 1 + i, cz - 1 + j));
    for (int j = 0; j < h; j++)
        for (int i = 0; i < w; i++) {
            float *c = &t[(j + 1) * (w + 2) + i + 1];
            out[j * w + i] = c[1] - c[-1] + c[w + 2] - c[-(w + 2)];
        }
    free(t);
}

/* Best correlation with the template within +-m cells of a candidate. */
static double correlate(int cx, int cz, int m, int *bx, int *bz)
{
    int w = W + 2 * m, h = H + 2 * m;
    float *s = malloc(sizeof(float) * w * h);
    window_slopes(cx - m, cz - m, w, h, s);
    double best = -1;
    for (int oj = 0; oj <= 2 * m; oj++)
        for (int oi = 0; oi <= 2 * m; oi++) {
            double n = 0, sa = 0, sb = 0, aa = 0, bb = 0, ab = 0;
            for (int j = 0; j < H; j++)
                for (int i = 0; i < W; i++) {
                    if (!mask[j][i]) continue;
                    double a = s[(j + oj) * w + i + oi], b = slope[j][i];
                    n++; sa += a; sb += b; aa += a * a; bb += b * b; ab += a * b;
                }
            double r = (ab - sa * sb / n) /
                       sqrt((aa - sa * sa / n + 1) * (bb - sb * sb / n + 1e-9));
            if (r > best) { best = r; *bx = cx - m + oi; *bz = cz - m + oj; }
        }
    free(s);
    return best;
}

/*
 * Cheap first pass. Adding the slopes along a diagonal telescopes to the height
 * difference between its two ends, so 8 cells need only 2 height samples.
 */
static float diag[STEP][STEP][H / STEP + 1][W / STEP + 1], energy[STEP][STEP];

static void build_diagonals(void)
{
    for (int az = 0; az < STEP; az++)
        for (int ax = 0; ax < STEP; ax++)
            for (int q = 0; q < (H - 1 - az) / STEP; q++)
                for (int p = 0; p < (W - 1 - ax) / STEP; p++) {
                    float t = 0;
                    for (int k = 0; k <= STEP; k++) {
                        int z = az + q * STEP + k, x = ax + p * STEP + k;
                        t += slope[z][x] * mask[z][x] * (k == 0 || k == STEP ? 0.25f : 0.5f);
                    }
                    diag[az][ax][q][p] = t;
                    t = fmaxf(-16, fminf(16, t));
                    energy[az][ax] += t * t;
                }
}

/* Rough deep-ocean test on two climate noises; much cheaper than a height. */
static int deep_ocean_like(int cx, int cz)
{
    double c = sampleDoublePerlin(&tn.g.bn.climate[NP_CONTINENTALNESS], cx, 0, cz);
    if (c >= -0.44 || c <= -1.07) return 0;
    double t = sampleDoublePerlin(&tn.g.bn.climate[NP_TEMPERATURE], cx, 0, cz);
    return t > -0.17 && t < 0.22;
}

static void search_tile(int X, int Z)
{
    enum { B = TILE / 16 + 4 };
    char ok[B][B];
    static __thread char valid[TILE][TILE], need[GX][GX];
    static __thread float h[GX][GX];
    int any = 0;

    for (int j = 0; j < B; j++)
        for (int i = 0; i < B; i++)
            any |= ok[j][i] = deep_ocean_like(X + i * 16, Z + j * 16);
    if (!any) return;

    any = 0;
    memset(need, 0, sizeof need);
    for (int j = 0; j < TILE; j++)
        for (int i = 0; i < TILE; i++) {
            int good = 1;
            for (int q = (j + 15) / 16; q <= (j + H - 1) / 16 && good; q++)
                for (int p = (i + 15) / 16; p <= (i + W - 1) / 16; p++)
                    if (!ok[q][p]) { good = 0; break; }
            valid[j][i] = good;
            if (!good) continue;
            any = 1;
            for (int q = (j + STEP - 1) / STEP; q <= (j + H - 1) / STEP; q++)
                for (int p = (i + STEP - 1) / STEP; p <= (i + W - 1) / STEP; p++)
                    need[q][p] = 1;
        }
    if (!any) return;

    for (int q = 0; q < GX; q++)
        for (int p = 0; p < GX; p++)
            h[q][p] = need[q][p] ? height(X + p * STEP, Z + q * STEP) : 0;

    for (int j = 0; j < TILE && !found; j++)
        for (int i = 0; i < TILE && !found; i++) {
            if (!valid[j][i]) continue;
            int q0 = (j + STEP - 1) / STEP, p0 = (i + STEP - 1) / STEP;
            int az = q0 * STEP - j, ax = p0 * STEP - i;
            float err = 0, limit = COARSE_LIMIT * energy[az][ax];
            for (int q = 0; q < (H - 1 - az) / STEP && err <= limit; q++)
                for (int p = 0; p < (W - 1 - ax) / STEP; p++) {
                    float d = h[q0 + q + 1][p0 + p + 1] - h[q0 + q][p0 + p] - diag[az][ax][q][p];
                    d = fminf(fabsf(d), 9);
                    err += d * d;
                }
            if (err > limit) continue;

            int bx, bz;
            if (correlate(X + i, Z + j, 1, &bx, &bz) < 0.6) continue;
            double r = correlate(bx, bz, 4, &bx, &bz);
            if (r < 0.85) continue;
            pthread_mutex_lock(&lock);
            if (!found) { found = 1; printf("HIT %.3f %d %d\n", r, bx * 4, bz * 4); }
            pthread_mutex_unlock(&lock);
        }
}

static void *worker(void *arg)
{
    (void)arg;
    while (!found) {
        pthread_mutex_lock(&lock);
        long k = next_tile++;
        pthread_mutex_unlock(&lock);
        if (k >= ntiles) break;
        search_tile(tiles[k][0] * TILE, tiles[k][1] * TILE);
    }
    return NULL;
}

static int nearer(const void *a, const void *b)
{
    const int *p = a, *q = b;
    long d = (long)p[0] * p[0] + (long)p[1] * p[1] - (long)q[0] * q[0] - (long)q[1] * q[1];
    return d < 0 ? -1 : d > 0;
}

int main(int argc, char **argv)
{
    if (argc != 5) { fprintf(stderr, "run this through the_hidden_dungeon.py\n"); return 2; }
    setupTerrainNoise(&tn, MC_26_4, 0);
    initTerrainNoise(&tn, strtoll(argv[1], NULL, 10), DIM_OVERWORLD);

    if (!strcmp(argv[2], "dump")) {
        window_slopes(atoi(argv[3]) / 4, atoi(argv[4]) / 4, W, H, &slope[0][0]);
        for (int j = 0; j < H; j++)
            for (int i = 0; i < W; i++) printf("%g%c", slope[j][i], i == W - 1 ? '\n' : ' ');
        return 0;
    }

    FILE *f = fopen(argv[2], "rb");
    if (!f || fread(slope, sizeof slope, 1, f) != 1 || fread(mask, sizeof mask, 1, f) != 1) {
        fprintf(stderr, "cannot read template\n");
        return 2;
    }
    fclose(f);
    build_diagonals();

    int r0 = atoi(argv[3]), r1 = atoi(argv[4]);
    tiles = malloc(sizeof(int[2]) * (size_t)(2 * r1 + 1) * (2 * r1 + 1));
    for (int z = -r1; z <= r1; z++)
        for (int x = -r1; x <= r1; x++)
            if (abs(x) >= r0 || abs(z) >= r0) { tiles[ntiles][0] = x; tiles[ntiles++][1] = z; }
    qsort(tiles, ntiles, sizeof *tiles, nearer);

    int n = (int)sysconf(_SC_NPROCESSORS_ONLN);
    if (n < 1) n = 1;
    if (n > THREADS) n = THREADS;
    pthread_t t[THREADS];
    for (int i = 0; i < n; i++) pthread_create(&t[i], NULL, worker, NULL);
    for (int i = 0; i < n; i++) pthread_join(t[i], NULL);
    return found ? 0 : 1;
}
