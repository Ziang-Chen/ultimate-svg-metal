// Batch-one Q8 gate and up projections. Each SIMD group computes four rows.
const uint lane = thread_index_in_simdgroup;
const uint rank = threadgroup_position_in_grid.y;
const uint expert = indices[rank];
const uint first_row = (thread_position_in_grid.x / 32) * ROWS;
float gate_acc[ROWS] = {0};
float up_acc[ROWS] = {0};
for (uint block = 0; block < K; block += 32 * LANE_K) {
    uint k = block + lane * LANE_K;
    float a[LANE_K];
    float sum_x = 0;
    for (uint j = 0; j < LANE_K; ++j) {
        a[j] = float(x[k + j]);
        sum_x += a[j];
    }
    for (uint r = 0; r < ROWS; ++r) {
        uint row = expert * N + first_row + r;
        uint offset = row * (K / 4) + k / 4;
        uint group = row * (K / 64) + k / 64;
        float dot_g = 0, dot_u = 0;
        for (uint p = 0; p < LANE_K / 4; ++p) {
            uchar4 wg = as_type<uchar4>(gate_w[offset + p]);
            uchar4 wu = as_type<uchar4>(up_w[offset + p]);
            for (uint j = 0; j < 4; ++j) {
                dot_g += a[4 * p + j] * float(wg[j]);
                dot_u += a[4 * p + j] * float(wu[j]);
            }
        }
        gate_acc[r] += float(gate_s[group]) * dot_g + sum_x * float(gate_b[group]);
        up_acc[r] += float(up_s[group]) * dot_u + sum_x * float(up_b[group]);
    }
}
for (uint r = 0; r < ROWS; ++r) {
    bfloat gate = bfloat(simd_sum(gate_acc[r]));
    bfloat up = bfloat(simd_sum(up_acc[r]));
    if (lane == 0) {
        uint col = rank * N + first_row + r;
        bfloat magnitude = bfloat(metal::precise::exp(metal::abs(float(gate))));
        auto tail = 1 / (1 + magnitude);
        bfloat sigmoid = (gate < 0) ? tail : 1 - tail;
        out[col] = bfloat(gate * sigmoid) * up;
    }
}
