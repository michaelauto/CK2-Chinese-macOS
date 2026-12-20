#include "gpu.hpp"
#include <fstream>
#include <iostream>
#include <iterator>

int main(int argc, char** argv) try {
    if (argc != 3) return 2;
    std::ifstream metrics(argv[1]), texture(argv[2], std::ios::binary);
    auto font = ck2audit::read_font(metrics);
    std::string bytes(std::istreambuf_iterator<char>(texture), {});
    ck2audit::AlphaAtlas atlas(bytes);
    ck2audit::Mask pixels{};
    return ck2audit::rasterize(font,atlas,pixels) ? 0 : 1;
} catch (const std::exception& ex) {
    std::cerr << ex.what() << '\n';
    return 1;
}
