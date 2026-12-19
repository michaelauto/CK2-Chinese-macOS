#include "text.hpp"
#include <iostream>
#include <iterator>
#include <map>

using namespace audit;
using namespace std::literals;
#define CHECK(expr) do { if (!(expr)) throw std::runtime_error(#expr); } while (false)

void test(std::string_view mode) {
    if (mode == "decode") {
        CHECK(next("A").id == 65 && next("\xff").id == 255);
        CHECK(next("\x10" "AN").id == 0x4e41);
        CHECK(next("\x11PN").id == 0x4e41);
        CHECK(next("\x12" "AE").id == 0x4e41);
        CHECK(next("\x13PE").id == 0x4e41);
        CHECK(next("\x10\x11N").bytes == 3);
    } else if (mode == "boundaries") {
        CHECK(next("").bytes == 0);
        CHECK(next("\x10").truncated && next("\x13P").bytes == 2);
        CHECK(next("\x10\x8f\x09").id == 0x2026);
        CHECK(next("\x10\x90\x09").id == 0x990);
        CHECK(next("\x11\0\0"sv).id == 0xfff1);
        CHECK(next("\x12\0\xf7"sv).id == 0x2026);
    } else if (mode == "font") {
        std::istringstream ok("info face=demo\nchar id= 20000 x=1 page=0 xadvance= 14\r\n");
        CHECK(read_font(ok).at(20000) == 14);
        for (auto bad : {"", "char id=1", "char id=2 page=1 xadvance=1",
                         "char id=1 page=0 xadvance=0\nchar id=1 page=0 xadvance=1"}) {
            std::istringstream in(bad);
            try { read_font(in); } catch (const std::runtime_error&) { continue; }
            throw std::runtime_error("accepted invalid font");
        }
    } else if (mode == "layout") {
        Widths widths{{65, 5}, {0x4e41, 14}, {0x2026, 7}};
        auto s = "A\x11PNA"sv;
        for (unsigned n = 0; n <= 24; ++n)
            CHECK(fit(s, widths, n) == (n < 5 ? 0u : n < 19 ? 1u : n < 24 ? 4u : 5u));
        CHECK(fit(s.substr(1), widths, 14) == 3);
        CHECK(fit("A\r\nA", widths, 20) == 1);
        CHECK(fit("A\x10P", widths, 20) == 1);
        CHECK(fit("B", widths, 7) == 1);
    } else throw std::runtime_error("unknown mode");
}

int main(int argc, char** argv) try {
    CHECK(argc == 2);
    std::string_view mode(argv[1]);
    if (mode == "csv") {
        std::string bytes(std::istreambuf_iterator<char>(std::cin), {});
        std::string_view s(bytes);
        std::map<unsigned, unsigned> counts;
        while (!s.empty()) {
            auto u = next(s);
            CHECK(!u.truncated);
            if (u.id >= 0x4e00 && u.id <= 0x9fff) ++counts[u.id];
            s.remove_prefix(u.bytes);
        }
        for (auto [id, count] : counts) std::cout << id << ' ' << count << '\n';
    } else if (mode == "metrics") {
        for (auto [id, width] : read_font(std::cin)) std::cout << id << ' ' << width << '\n';
    } else test(mode);
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
