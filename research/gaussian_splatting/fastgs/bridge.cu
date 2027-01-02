// SPDX-License-Identifier: GPL-3.0-or-later
#include "core/cuda/memory_arena.hpp"
#include "rasterization_api.h"
#include <string>

// Use a single call for either rendering or replay with an upstream derivative.
// Tensor layout and order are defined in fastgs_api.py.
extern "C" __declspec(dllexport) const char* rasterize(
    int n, int w, int h, float fx, float fy, float cx, float cy,
    float** t, int backward) {
    using namespace fast_lfs::rasterization;
    static thread_local std::string message;
    auto& arena = lfs::core::GlobalArenaManager::instance();
    try {
        auto ctx = forward_raw(t[0],t[1],t[2],t[3],t[4],nullptr,t[5],t[6],t[7],t[8],
                               n,1,0,w,h,fx,fy,cx,cy,0.01f,100.f);
        if (!ctx.success) throw std::runtime_error("FastGS forward failed");
        if (backward && ctx.n_instances) {
            auto result = backward_raw(nullptr,t[9],t[10],t[7],t[8],t[0],t[1],t[2],nullptr,
                                       t[5],t[6],ctx,t[11],t[12],t[13],t[14],t[15],nullptr,
                                       nullptr,n,1,0,w,h,fx,fy,cx,cy);
            if (!result.success) throw std::runtime_error("FastGS backward failed");
        }
        arena.end_frame(ctx.frame_id);
        auto err = cudaGetLastError();
        if (err != cudaSuccess) throw std::runtime_error(cudaGetErrorString(err));
        return nullptr;
    } catch (const std::exception& err) {
        arena.end_frame(1);
        message = err.what();
        return message.c_str();
    }
}
