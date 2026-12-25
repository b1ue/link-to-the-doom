/* Minimal SPC700 + S-DSP renderer for ALttP's sound driver.
 *
 * usage: spc_render ram.bin port value seconds out.raw [loop]
 *
 * Boots the 64 KB image at $0800, lets the driver initialise, writes `value`
 * to CPU port 0..3 and records signed 16-bit stereo at 32 kHz. With `loop` it
 * prints "loop START END" (in samples) once the driver's song position repeats.
 */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint8_t u8; typedef int8_t s8; typedef uint16_t u16; typedef int16_t s16;

static u8 ram[65536], dsp[128], in_port[4], out_port[4], dsp_addr, control;
static u8 A, X, Y, SP; static u16 PC;
static int N, V, P, B, H, I, Z, C;
static int cycles;
static struct { int on, target, div, stage, out, period; } timer[3];

/* ---------------------------------------------------------------- S-DSP */

enum { ATTACK, DECAY, SUSTAIN, RELEASE };
static struct {
    int on, stage, env, pos, addr, start_delay, hist1, hist2, buf[12], out;
} voice[8];
static int gauss[512], noise_lfsr = 0x4000, counter, echo_pos, fir_pos;
static int fir_l[8], fir_r[8];
static u8 kon_pending;

static const int rates[32] = {
    0, 2048, 1536, 1280, 1024, 768, 640, 512, 384, 320, 256, 192, 160, 128, 96, 80,
    64, 48, 40, 32, 24, 20, 16, 12, 10, 8, 6, 5, 4, 3, 2, 1 };
static const int rate_offset[32] = {
    0, 0, 1040, 536, 0, 1040, 536, 0, 1040, 536, 0, 1040, 536, 0, 1040, 536,
    0, 1040, 536, 0, 1040, 536, 0, 1040, 536, 0, 1040, 536, 0, 1040, 0, 0 };

static int clamp16(int v) { return v > 32767 ? 32767 : v < -32768 ? -32768 : v; }
static int tick(int r) { return r && (counter + rate_offset[r]) % rates[r] == 0; }

static void init_gauss(void) {
    double t[512];
    for (int n = 0; n < 512; n++) {
        double k = 0.5 + n;
        double s = sin(M_PI * k * 1.280 / 1024);
        double a = (cos(M_PI * k * 2.000 / 1023) - 1) * 0.50;
        double b = (cos(M_PI * k * 4.000 / 1023) - 1) * 0.08;
        t[511 - n] = s * (a + b + 1.0) / k;
    }
    for (int p = 0; p < 128; p++) {
        double sum = t[p] + t[p + 256] + t[511 - p] + t[255 - p], k = 2048.0 / sum;
        gauss[p] = (int)(t[p] * k + .5); gauss[p + 256] = (int)(t[p + 256] * k + .5);
        gauss[511 - p] = (int)(t[511 - p] * k + .5); gauss[255 - p] = (int)(t[255 - p] * k + .5);
    }
}

/* Decode one 9-byte block. The last three samples of the previous one stay in
 * front of it for interpolation. */
static void brr_block(int v) {
    int h = ram[voice[v].addr & 0xFFFF], shift = h >> 4, filter = h >> 2 & 3;
    int *b = voice[v].buf;
    (void)b;
    extern int brr_out[8][19];
    int *o = brr_out[v];
    o[0] = o[16]; o[1] = o[17]; o[2] = o[18];
    for (int i = 0; i < 16; i++) {
        int byte = ram[(voice[v].addr + 1 + i / 2) & 0xFFFF];
        int s = i & 1 ? byte & 15 : byte >> 4;
        if (s > 7) s -= 16;
        s = shift <= 12 ? (s * (1 << shift)) >> 1 : (s < 0 ? -2048 : 0);
        int p1 = voice[v].hist1, p2 = voice[v].hist2;
        if (filter == 1) s += p1 + (-p1 >> 4);
        else if (filter == 2) s += p1 * 2 + (-p1 * 3 >> 5) - p2 + (p2 >> 4);
        else if (filter == 3) s += p1 * 2 + (-p1 * 13 >> 6) - p2 + (p2 * 3 >> 4);
        s = clamp16(s);
        s = (s16)(s * 2) >> 1;      /* 15-bit wrap */
        voice[v].hist2 = p1; voice[v].hist1 = s;
        o[3 + i] = s;
    }
}
int brr_out[8][19];

static void envelope(int v) {
    u8 *r = dsp + v * 16;
    int e = voice[v].env;
    if (voice[v].stage == RELEASE) { voice[v].env = e > 8 ? e - 8 : 0; return; }
    int rate, step;
    if (r[5] & 0x80) {
        if (voice[v].stage == ATTACK) {
            rate = (r[5] & 15) * 2 + 1; step = rate == 31 ? 1024 : 32;
        } else {
            step = -(((e - 1) >> 8) + 1);
            rate = voice[v].stage == DECAY ? (r[5] >> 4 & 7) * 2 + 16 : r[6] & 31;
        }
    } else {
        int g = r[7];
        if (!(g & 0x80)) { voice[v].env = (g & 0x7F) * 16; return; }
        rate = g & 31;
        switch (g >> 5 & 3) {
        case 0: step = -32; break;
        case 1: step = -(((e - 1) >> 8) + 1); break;
        case 2: step = 32; break;
        default: step = e < 0x600 ? 32 : 8;
        }
    }
    if (!tick(rate)) return;
    e += step;
    if (e > 0x7FF) { e = 0x7FF; if (voice[v].stage == ATTACK) voice[v].stage = DECAY; }
    if (e < 0) e = 0;
    voice[v].env = e;
    if (voice[v].stage == DECAY && (e >> 8) <= (r[6] >> 5)) voice[v].stage = SUSTAIN;
}

static void dsp_sample(s16 *out) {
    int ml = 0, mr = 0, el = 0, er = 0, prev = 0;
    counter = (counter + 30719) % 30720;
    if (tick(dsp[0x6C] & 31))
        noise_lfsr = (noise_lfsr >> 1) | (((noise_lfsr ^ noise_lfsr >> 1) & 1) << 14);
    u8 kon = 0;
    if (counter & 1) { kon = kon_pending; kon_pending = 0; }

    for (int v = 0; v < 8; v++) {
        u8 *r = dsp + v * 16;
        if (dsp[0x5C] >> v & 1) voice[v].stage = RELEASE;
        if (kon >> v & 1 && !(dsp[0x5C] >> v & 1)) {
            int dir = dsp[0x5D] * 256 + r[4] * 4;
            voice[v].addr = ram[dir & 0xFFFF] | ram[(dir + 1) & 0xFFFF] << 8;
            voice[v].on = 1; voice[v].stage = ATTACK; voice[v].env = 0; voice[v].pos = 0;
            voice[v].hist1 = voice[v].hist2 = 0; voice[v].start_delay = 5;
            memset(brr_out[v], 0, sizeof brr_out[v]);
            brr_block(v);
            dsp[0x7C] &= ~(1 << v);
        }
        int s = 0;
        if (voice[v].on && voice[v].start_delay) voice[v].start_delay--;
        else if (voice[v].on) {
            int i = voice[v].pos >> 12, f = voice[v].pos >> 4 & 255, *o = brr_out[v] + i;
            if (dsp[0x3D] >> v & 1) s = (s16)(noise_lfsr * 2) >> 1;
            else {
                s = gauss[255 - f] * o[0] >> 11;
                s += gauss[511 - f] * o[1] >> 11;
                s += gauss[256 + f] * o[2] >> 11;
                s = (s16)(s * 2) >> 1;
                s += gauss[f] * o[3] >> 11;
                s = clamp16(s * 2) >> 1;
            }
            s = (s * voice[v].env >> 11) * 2;
            envelope(v);
            int pitch = (r[2] | r[3] << 8) & 0x3FFF;
            if (v && dsp[0x2D] >> v & 1) pitch += (prev >> 5) * pitch >> 10;
            if (pitch > 0x3FFF) pitch = 0x3FFF;
            if (pitch < 0) pitch = 0;
            voice[v].pos += pitch;
            if (voice[v].pos >= 0x10000) {
                voice[v].pos -= 0x10000;
                int h = ram[voice[v].addr & 0xFFFF];
                if (h & 1) {
                    dsp[0x7C] |= 1 << v;
                    if (!(h & 2)) { voice[v].on = 0; voice[v].env = 0; }
                    int dir = dsp[0x5D] * 256 + r[4] * 4 + 2;
                    voice[v].addr = ram[dir & 0xFFFF] | ram[(dir + 1) & 0xFFFF] << 8;
                } else voice[v].addr += 9;
                if (voice[v].on) brr_block(v);
            }
        }
        r[8] = voice[v].env >> 4; r[9] = s >> 8;
        prev = s;
        int l = s * (s8)r[0] >> 7, q = s * (s8)r[1] >> 7;
        ml = clamp16(ml + l); mr = clamp16(mr + q);
        if (dsp[0x4D] >> v & 1) { el = clamp16(el + l); er = clamp16(er + q); }
    }

    u16 at = dsp[0x6D] * 256 + echo_pos;
    fir_pos = (fir_pos + 1) & 7;
    fir_l[fir_pos] = (s16)(ram[at] | ram[(u16)(at + 1)] << 8) >> 1;
    fir_r[fir_pos] = (s16)(ram[(u16)(at + 2)] | ram[(u16)(at + 3)] << 8) >> 1;
    int fl = 0, fr = 0;
    for (int i = 0; i < 8; i++) {
        int k = (fir_pos + 1 + i) & 7, c = (s8)dsp[i * 16 + 15];
        fl += fir_l[k] * c >> 6; fr += fir_r[k] * c >> 6;
    }
    fl = clamp16(fl) & ~1; fr = clamp16(fr) & ~1;
    if (!(dsp[0x6C] & 0x20)) {
        int l = clamp16(el + (fl * (s8)dsp[0x0D] >> 7)) & ~1, q = clamp16(er + (fr * (s8)dsp[0x0D] >> 7)) & ~1;
        ram[at] = l; ram[(u16)(at + 1)] = l >> 8; ram[(u16)(at + 2)] = q; ram[(u16)(at + 3)] = q >> 8;
    }
    echo_pos += 4;
    if (echo_pos >= ((dsp[0x7D] & 15) ? (dsp[0x7D] & 15) * 2048 : 4)) echo_pos = 0;

    out[0] = clamp16((ml * (s8)dsp[0x0C] >> 7) + (fl * (s8)dsp[0x2C] >> 7));
    out[1] = clamp16((mr * (s8)dsp[0x1C] >> 7) + (fr * (s8)dsp[0x3C] >> 7));
    if (dsp[0x6C] & 0x40) out[0] = out[1] = 0;
}

/* ---------------------------------------------------------------- SPC700 */

static u8 rd(u16 a) {
    if (a >= 0xF0 && a <= 0xFF) switch (a) {
    case 0xF2: return dsp_addr;
    case 0xF3: return dsp[dsp_addr & 127];
    case 0xF4: case 0xF5: case 0xF6: case 0xF7: return in_port[a - 0xF4];
    case 0xFD: case 0xFE: case 0xFF: { int t = a - 0xFD, v = timer[t].out; timer[t].out = 0; return v; }
    case 0xF0: case 0xF1: case 0xFA: case 0xFB: case 0xFC: return 0;
    }
    return ram[a];
}

static void wr(u16 a, u8 v) {
    ram[a] = v;
    if (a < 0xF0 || a > 0xFF) return;
    if (a == 0xF1) {
        for (int t = 0; t < 3; t++) {
            int on = v >> t & 1;
            if (on && !timer[t].on) timer[t].div = timer[t].stage = timer[t].out = 0;
            timer[t].on = on;
        }
        if (v & 0x10) in_port[0] = in_port[1] = 0;
        if (v & 0x20) in_port[2] = in_port[3] = 0;
        control = v;
    } else if (a == 0xF2) dsp_addr = v;
    else if (a == 0xF3) {
        if (dsp_addr & 0x80) return;
        if (dsp_addr == 0x7C) { dsp[0x7C] = 0; return; }
        dsp[dsp_addr] = v;
        if (dsp_addr == 0x4C) kon_pending = v;
    } else if (a >= 0xF4 && a <= 0xF7) out_port[a - 0xF4] = v;
    else if (a >= 0xFA && a <= 0xFC) timer[a - 0xFA].target = v ? v : 256;
}

static void run_timers(int n) {
    for (int t = 0; t < 3; t++) {
        if (!timer[t].on) continue;
        timer[t].div += n;
        while (timer[t].div >= timer[t].period) {
            timer[t].div -= timer[t].period;
            if (++timer[t].stage >= timer[t].target) { timer[t].stage = 0; timer[t].out = (timer[t].out + 1) & 15; }
        }
    }
}

#define DPG (P ? 0x100 : 0)
static u8 imm(void) { return ram[PC++]; }
static u16 imm16(void) { u16 v = ram[PC] | ram[(u16)(PC + 1)] << 8; PC += 2; return v; }
static u8 nz(u8 v) { N = v >> 7; Z = !v; return v; }
static void push(u8 v) { ram[0x100 + SP--] = v; }
static u8 pop(void) { return ram[0x100 + ++SP]; }
static u16 dpw(u8 a) { return rd(DPG + a) | rd(DPG + (u8)(a + 1)) << 8; }
static u8 psw(void) { return N << 7 | V << 6 | P << 5 | B << 4 | H << 3 | I << 2 | Z << 1 | C; }
static void setpsw(u8 v) { N = v >> 7; V = v >> 6 & 1; P = v >> 5 & 1; B = v >> 4 & 1; H = v >> 3 & 1; I = v >> 2 & 1; Z = v >> 1 & 1; C = v & 1; }

static u8 alu(int op, u8 a, u8 b) {
    int r;
    switch (op) {
    case 0: return nz(a | b);
    case 1: return nz(a & b);
    case 2: return nz(a ^ b);
    case 3: r = a - b; C = r >= 0; nz(r); return a;
    case 5: b = ~b; /* fall through */
    case 4:
        r = a + b + C;
        V = (~(a ^ b) & (a ^ r)) >> 7 & 1; H = (a ^ b ^ r) >> 4 & 1; C = r > 255;
        return nz(r);
    }
    return nz(b);
}
static u8 shift(int op, u8 v) {
    int c = C;
    switch (op) {
    case 0: C = v >> 7; return nz(v << 1);
    case 1: C = v >> 7; return nz(v << 1 | c);
    case 2: C = v & 1; return nz(v >> 1);
    default: C = v & 1; return nz(v >> 1 | c << 7);
    }
}
static void branch(int t) { s8 d = imm(); if (t) { PC += d; cycles += 2; } }

static const u8 cyc[256] = {
    2,8,4,5,3,4,3,6,2,6,5,4,5,4,6,8, 2,8,4,5,4,5,5,6,5,5,6,5,2,2,4,6,
    2,8,4,5,3,4,3,6,2,6,5,4,5,4,5,4, 2,8,4,5,4,5,5,6,5,5,6,5,2,2,3,8,
    2,8,4,5,3,4,3,6,2,6,4,4,5,4,6,6, 2,8,4,5,4,5,5,6,5,5,4,5,2,2,4,3,
    2,8,4,5,3,4,3,6,2,6,4,4,5,4,5,5, 2,8,4,5,4,5,5,6,5,5,5,5,2,2,3,6,
    2,8,4,5,3,4,3,6,2,6,5,4,5,2,4,5, 2,8,4,5,4,5,5,6,5,5,5,5,2,2,12,5,
    3,8,4,5,3,4,3,6,2,6,4,4,5,2,4,4, 2,8,4,5,4,5,5,6,5,5,5,5,2,2,3,4,
    3,8,4,5,4,5,4,7,2,5,6,4,5,2,4,9, 2,8,4,5,5,6,6,7,4,5,5,5,2,2,6,3,
    2,8,4,5,3,4,3,6,2,4,5,3,4,3,4,3, 2,8,4,5,4,5,5,6,3,4,5,4,2,2,4,3 };

/* Operand address for the eight regular addressing modes, columns 4-7 and 14-17. */
static u16 mode(int lo, int hi) {
    u8 d;
    if (!hi) switch (lo) {
        case 4: return DPG + imm();
        case 5: return imm16();
        case 6: return DPG + X;
        default: d = imm() + X; return dpw(d);
    }
    switch (lo) {
        case 4: return DPG + (u8)(imm() + X);
        case 5: return imm16() + X;
        case 6: return imm16() + Y;
        default: d = imm(); return dpw(d) + Y;
    }
}

static void step(void) {
    u8 op = imm(); int lo = op & 15, hi = op >> 4, odd = hi & 1, grp = op >> 5; u8 a, b; u16 w; int r;
    cycles += cyc[op];
    if (lo == 1) { push(PC >> 8); push(PC); PC = ram[0xFFDE - hi * 2] | ram[0xFFDF - hi * 2] << 8; return; }
    if (lo == 2) { a = DPG ? 0 : 0; w = DPG + imm(); r = rd(w); wr(w, odd ? r & ~(1 << grp) : r | 1 << grp); (void)a; return; }
    if (lo == 3) { r = rd(DPG + imm()) >> grp & 1; branch(odd ? !r : r); return; }
    if (lo >= 4 && lo <= 7) {
        w = mode(lo, odd);
        if (grp < 6) A = alu(grp, A, rd(w));
        else if (grp == 6) wr(w, A);
        else A = nz(rd(w));
        return;
    }
    if (lo == 8 && grp < 6) {
        if (!odd) A = alu(grp, A, imm());
        else { b = imm(); w = DPG + imm(); r = alu(grp, rd(w), b); if (grp != 3) wr(w, r); }
        return;
    }
    if (lo == 9 && grp < 6) {
        if (!odd) { b = rd(DPG + imm()); w = DPG + imm(); } else { b = rd(DPG + Y); w = DPG + X; }
        r = alu(grp, rd(w), b); if (grp != 3) wr(w, r);
        return;
    }
    if ((lo == 11 || lo == 12) && grp < 4) {
        if (lo == 12 && odd) { A = shift(grp, A); return; }
        w = lo == 12 ? imm16() : odd ? DPG + (u8)(imm() + X) : DPG + imm();
        wr(w, shift(grp, rd(w)));
        return;
    }
    switch (op) {
    case 0x00: break;
    case 0x10: branch(!N); break;  case 0x30: branch(N); break;
    case 0x50: branch(!V); break;  case 0x70: branch(V); break;
    case 0x90: branch(!C); break;  case 0xB0: branch(C); break;
    case 0xD0: branch(!Z); break;  case 0xF0: branch(Z); break;
    case 0x20: P = 0; break; case 0x40: P = 1; break;
    case 0x60: C = 0; break; case 0x80: C = 1; break;
    case 0xA0: I = 1; break; case 0xC0: I = 0; break;
    case 0xE0: V = H = 0; break; case 0xED: C = !C; break;
    /* moves */
    case 0xC8: r = X - imm(); C = r >= 0; nz(r); break;
    case 0xD8: wr(DPG + imm(), X); break;
    case 0xE8: A = nz(imm()); break;
    case 0xF8: X = nz(rd(DPG + imm())); break;
    case 0xC9: wr(imm16(), X); break;
    case 0xD9: wr(DPG + (u8)(imm() + Y), X); break;
    case 0xE9: X = nz(rd(imm16())); break;
    case 0xF9: X = nz(rd(DPG + (u8)(imm() + Y))); break;
    case 0xCB: wr(DPG + imm(), Y); break;
    case 0xDB: wr(DPG + (u8)(imm() + X), Y); break;
    case 0xEB: Y = nz(rd(DPG + imm())); break;
    case 0xFB: Y = nz(rd(DPG + (u8)(imm() + X))); break;
    case 0xCC: wr(imm16(), Y); break;
    case 0xEC: Y = nz(rd(imm16())); break;
    case 0x8D: Y = nz(imm()); break; case 0xCD: X = nz(imm()); break;
    case 0x5D: X = nz(A); break; case 0x7D: A = nz(X); break;
    case 0xDD: A = nz(Y); break; case 0xFD: Y = nz(A); break;
    case 0x9D: X = nz(SP); break; case 0xBD: SP = X; break;
    case 0xAF: wr(DPG + X++, A); break; case 0xBF: A = nz(rd(DPG + X++)); break;
    case 0x8F: b = imm(); wr(DPG + imm(), b); break;
    case 0xFA: b = rd(DPG + imm()); wr(DPG + imm(), b); break;
    /* compare */
    case 0xAD: r = Y - imm(); C = r >= 0; nz(r); break;
    case 0x3E: r = X - rd(DPG + imm()); C = r >= 0; nz(r); break;
    case 0x7E: r = Y - rd(DPG + imm()); C = r >= 0; nz(r); break;
    case 0x1E: r = X - rd(imm16()); C = r >= 0; nz(r); break;
    case 0x5E: r = Y - rd(imm16()); C = r >= 0; nz(r); break;
    /* increment / decrement */
    case 0x8B: w = DPG + imm(); wr(w, nz(rd(w) - 1)); break;
    case 0x9B: w = DPG + (u8)(imm() + X); wr(w, nz(rd(w) - 1)); break;
    case 0xAB: w = DPG + imm(); wr(w, nz(rd(w) + 1)); break;
    case 0xBB: w = DPG + (u8)(imm() + X); wr(w, nz(rd(w) + 1)); break;
    case 0x8C: w = imm16(); wr(w, nz(rd(w) - 1)); break;
    case 0xAC: w = imm16(); wr(w, nz(rd(w) + 1)); break;
    case 0x9C: A = nz(A - 1); break; case 0xBC: A = nz(A + 1); break;
    case 0x1D: X = nz(X - 1); break; case 0x3D: X = nz(X + 1); break;
    case 0xDC: Y = nz(Y - 1); break; case 0xFC: Y = nz(Y + 1); break;
    /* 16-bit */
    case 0x1A: case 0x3A:
        a = imm(); w = dpw(a) + (op == 0x3A ? 1 : -1);
        wr(DPG + a, w); wr(DPG + (u8)(a + 1), w >> 8); N = w >> 15; Z = !w; break;
    case 0x5A: r = (Y << 8 | A) - dpw(imm()); C = r >= 0; N = r >> 15 & 1; Z = !(r & 0xFFFF); break;
    case 0x7A: case 0x9A: {
        w = dpw(imm()); C = op == 0x9A;
        A = alu(op == 0x7A ? 4 : 5, A, w); Y = alu(op == 0x7A ? 4 : 5, Y, w >> 8);
        Z = !A && !Y; break; }
    case 0xBA: w = dpw(imm()); A = w; Y = w >> 8; N = w >> 15; Z = !w; break;
    case 0xDA: a = imm(); wr(DPG + a, A); wr(DPG + (u8)(a + 1), Y); break;
    case 0xCF: w = Y * A; A = w; Y = w >> 8; nz(Y); break;
    case 0x9E: {
        int ya = Y << 8 | A; V = Y >= X; H = (Y & 15) >= (X & 15);
        if (Y < X * 2) { A = ya / X; Y = ya % X; }
        else { A = 255 - (ya - (X << 9)) / (256 - X); Y = X + (ya - (X << 9)) % (256 - X); }
        nz(A); break; }
    case 0x9F: A = nz(A >> 4 | A << 4); break;
    case 0xDF: if (C || A > 0x99) { A += 0x60; C = 1; } if (H || (A & 15) > 9) A += 6; nz(A); break;
    case 0xBE: if (!C || A > 0x99) { A -= 0x60; C = 0; } if (!H || (A & 15) > 9) A -= 6; nz(A); break;
    /* bits */
    case 0x0E: case 0x4E: w = imm16(); b = rd(w); nz(A - b); wr(w, op == 0x0E ? b | A : b & ~A); break;
    case 0x0A: case 0x2A: case 0x4A: case 0x6A: case 0x8A: case 0xAA: case 0xCA: case 0xEA:
        w = imm16(); b = w >> 13; w &= 0x1FFF; r = rd(w) >> b & 1;
        switch (op >> 5) {
        case 0: C |= r; break; case 1: C |= !r; break; case 2: C &= r; break; case 3: C &= !r; break;
        case 4: C ^= r; break; case 5: C = r; break;
        case 6: wr(w, (rd(w) & ~(1 << b)) | C << b); break;
        case 7: wr(w, rd(w) ^ 1 << b); break;
        } break;
    /* flow */
    case 0x2F: branch(1); cycles -= 2; break;
    case 0x2E: b = rd(DPG + imm()); branch(A != b); break;
    case 0xDE: b = rd(DPG + (u8)(imm() + X)); branch(A != b); break;
    case 0x6E: w = DPG + imm(); b = rd(w) - 1; wr(w, b); branch(b != 0); break;
    case 0xFE: branch(--Y != 0); break;
    case 0x5F: PC = imm16(); break;
    case 0x1F: w = imm16() + X; PC = ram[w] | ram[(u16)(w + 1)] << 8; break;
    case 0x3F: w = imm16(); push(PC >> 8); push(PC); PC = w; break;
    case 0x4F: b = imm(); push(PC >> 8); push(PC); PC = 0xFF00 | b; break;
    case 0x6F: w = pop(); PC = w | pop() << 8; break;
    case 0x7F: setpsw(pop()); w = pop(); PC = w | pop() << 8; break;
    case 0x0D: push(psw()); break; case 0x2D: push(A); break; case 0x4D: push(X); break; case 0x6D: push(Y); break;
    case 0x8E: setpsw(pop()); break; case 0xAE: A = pop(); break; case 0xCE: X = pop(); break; case 0xEE: Y = pop(); break;
    default: fprintf(stderr, "unhandled opcode %02x at %04x\n", op, PC - 1); exit(2);
    }
}

static void run_sample(s16 *out) {
    static int budget;
    budget += 32;               /* 1.024 MHz / 32 kHz */
    while (budget > 0) { cycles = 0; step(); run_timers(cycles); budget -= cycles; }
    dsp_sample(out);
}

int main(int argc, char **argv) {
    if (argc < 6) return 1;
    FILE *f = fopen(argv[1], "rb");
    if (!f || fread(ram, 1, sizeof ram, f) != sizeof ram) return 1;
    fclose(f);
    int port = atoi(argv[2]), value = atoi(argv[3]), looped = argc > 6;
    long total = (long)(atof(argv[4]) * 32000);
    init_gauss();
    timer[0].period = timer[1].period = 128; timer[2].period = 16;
    for (int t = 0; t < 3; t++) timer[t].target = 256;
    dsp[0x6C] = 0xE0; SP = 0xEF; PC = 0x800;
    s16 s[2];
    for (int i = 0; i < 16000; i++) run_sample(s);
    in_port[port] = value;

    f = fopen(argv[5], "wb");
    if (!f) return 1;
    /* The driver keeps the pointer to its next song phrase at $40 and a counter
     * for repeated phrases at $42. The song has looped once both recur. */
    static struct { u16 at; u8 count; long n; } seen[4096];
    int visits = 0; long last = -1;
    for (long n = 0; n < total; n++) {
        run_sample(s);
        if (n == 1600 && port) in_port[port] = 0;
        fwrite(s, 2, 2, f);
        u16 at = ram[0x40] | ram[0x41] << 8;
        if (!looped || n < 3200 || at < 0x2900) continue;
        long key = (long)at << 8 | ram[0x42];
        if (key == last) continue;
        last = key;
        int i = 0;
        while (i < visits && (seen[i].at != at || seen[i].count != ram[0x42])) i++;
        if (i < visits) { printf("loop %ld %ld\n", seen[i].n, n); break; }
        if (visits < 4096) { seen[visits].at = at; seen[visits].count = ram[0x42]; seen[visits++].n = n; }
    }
    fclose(f);
    return 0;
}
