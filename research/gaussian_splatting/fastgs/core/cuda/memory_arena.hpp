// SPDX-License-Identifier: GPL-3.0-or-later
// Local replacement for the editor's scratch allocator. One frame per call.
#pragma once
#include <cuda_runtime.h>
#include <cstdint>
#include <stdexcept>
#include <vector>

namespace lfs::core {
class GlobalArenaManager {
    std::vector<void*> blocks;
public:
    static GlobalArenaManager& instance() {
        static thread_local GlobalArenaManager arena;
        return arena;
    }
    GlobalArenaManager& get_arena() { return *this; }
    uint64_t begin_frame() {
        if (!blocks.empty()) throw std::runtime_error("Overlapping FastGS frames");
        return 1;
    }
    auto get_allocator(uint64_t) {
        return [this](size_t bytes) -> char* {
            void* ptr = nullptr;
            if (cudaMallocAsync(&ptr, bytes ? bytes : 1, nullptr) != cudaSuccess) return nullptr;
            blocks.push_back(ptr);
            return static_cast<char*>(ptr);
        };
    }
    void end_frame(uint64_t) {
        for (auto p : blocks) cudaFreeAsync(p, nullptr);
        blocks.clear();
    }
};
}
