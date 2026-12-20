#include "event_draw.hpp"
#include "vertices.hpp"
#include "atlas.hpp"
#include <fstream>
#include <iostream>
#include <iterator>
#include <map>
#include <algorithm>

using namespace ck2audit;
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
        CHECK(first_field("\x10;N\x10\nN;rest") == "\x10;N\x10\nN");
        for (auto bad : {"\x10;", "value\n;", "no delimiter"}) {
            try { first_field(bad); } catch (const std::runtime_error&) { continue; }
            throw std::runtime_error("accepted broken localisation field");
        }
    } else if (mode == "font") {
        std::istringstream ok("info face=demo\nchar id= 20000 x=1 page=0 xadvance= 14\r\n");
        CHECK(read_font(ok).widths.at(20000) == 14);
        for (auto bad : {"", "char id=1", "char id=2 page=1 xadvance=1",
                         "char id=1 page=0 xadvance=0\nchar id=1 page=0 xadvance=1"}) {
            std::istringstream in(bad);
            try { read_font(in); } catch (const std::runtime_error&) { continue; }
            throw std::runtime_error("accepted invalid font");
        }
        // Control-looking payload bytes belong to the escaped glyph.
        for (unsigned low : {0x0a, 0x0d, 0x24, 0x40, 0x7b, 0xa3, 0xa4, 0xa7}) {
            const std::string text{'A', '\x10', static_cast<char>(low), 'N', 'A'};
            FontMetrics font(Widths{{65, 5}, {0x4e00 + low, 14}});
            CHECK(fit(text, font, 18) == 1);
            CHECK(fit(text, font, 19) == 4);
            CHECK(fit(text, font, 24) == 5);
        }
    } else if (mode == "dxt5") {
        std::string bytes(144, 0);
        bytes.replace(0,4,"DDS ");
        bytes.replace(84,4,"DXT5");
        bytes[4]=124; bytes[12]=4; bytes[16]=4; bytes[76]=32; bytes[80]=4;
        for (unsigned i=0; i<16; ++i)
            for (unsigned b=0; b<3; ++b)
                if (i & (1u<<b)) bytes[130+(3*i+b)/8] |= char(1u<<((3*i+b)%8));
        const unsigned expected[][8] = {{210,0,180,150,120,90,60,30},{0,200,40,80,120,160,0,255}};
        for (auto& row : expected) {
            bytes[128]=char(row[0]); bytes[129]=char(row[1]);
            AlphaAtlas atlas(bytes);
            for (unsigned i=0; i<16; ++i) CHECK(atlas.alpha(i%4,i/4) == row[i%8]);
        }
        bytes.pop_back();
        bool rejected = false;
        try { AlphaAtlas bad(bytes); } catch (const std::runtime_error&) { rejected=true; }
        CHECK(rejected);
    } else if (mode == "capacity") {
        FontData full;
        for (unsigned id=0; id<65536; ++id) {
            full.widths.emplace(id, id);
            full.rects.emplace(id, Rect{int(id), 0, 1, 1});
        }
        FontMetrics table(full);
        full = {};
        for (unsigned id=0; id<65536; ++id) {
            CHECK(table.contains(id) && table.advance(id) == id);
            CHECK(table.bounds(id).x == int(id));
        }
        CHECK(!table.contains(65536) && table.resolve(65536) == 0x2026);
        bool rejected = false;
        try { FontMetrics bad(Widths{{65536, 1}}); }
        catch (const std::out_of_range&) { rejected = true; }
        CHECK(rejected);
    } else if (mode == "extended") {
        std::istringstream input("char id=65 page=0 xadvance=5\n"
                                 "char id=20013 page=0 xadvance=14\n"
                                 "char id=8230 page=0 xadvance=7\n");
        FontMetrics first(read_font(input));
        auto second = first;
        auto mixed = "A\x10-N"sv; // A + U+4E2D
        CHECK(fit(mixed, first, 18) == 1);
        CHECK(fit(mixed, first, 19) == 4);
        second = FontMetrics(Widths{{255, 0}, {256, 9}, {65535, 10}, {0x2026, 6}});
        CHECK(second.advance(255) == 0 && second.advance(256) == 9);
        CHECK(second.advance(65535) == 10);
        CHECK(second.advance(65) == 6 && second.advance(20013) == 6);
        CHECK(first.advance(65) == 5 && first.advance(20013) == 14);
        FontMetrics decorative(Widths{{'?', 8}, {'A', 4}});
        CHECK(decorative.advance(0x2026) == 8);
        CHECK(decorative.advance(20013) == 8);
        CHECK(fit("A\x10-N", decorative, 11) == 1);
        CHECK(fit("A\x10-N", decorative, 12) == 4);
        bool rejected = false;
        try { FontMetrics(Widths{{65, 5}}).advance(20013); }
        catch (const std::runtime_error&) { rejected = true; }
        CHECK(rejected);
    } else if (mode == "kerning") {
        std::istringstream in("char id=65 page=0 xadvance=5\n"
                              "char id=20013 page=0 xadvance=14\n"
                              "kerning first=65 second=20013 amount=-2\n"
                              "kerning first=20013 second=65 amount=1\n");
        FontMetrics font(read_font(in));
        auto text = "A\x10-NA"sv;
        CHECK(fit(text, font, 16) == 1);
        CHECK(fit(text, font, 17) == 4);
        CHECK(fit(text, font, 22) == 4);
        const int expected[] = {0, 3, 18};
        unsigned count = 0;
        CHECK(layout(text, font, 23, [&](Unit, std::int64_t x) {
            CHECK(count < 3 && x == expected[count]);
            ++count;
        }) == 5);
        CHECK(count == 3);
    } else if (mode == "vertices") {
        FontData f;
        f.widths = {{65,5},{0x2026,7}};
        f.rects = {{65,{2,4,4,8,-1,2}}, {0x2026,{0,0,2,2,0,1}}};
        auto v = triangles(f, "AB", 8, 16, 12, 1, 16);
        CHECK(v.size() == 12 && v[0].x == 0 && v[0].y == 6);
        CHECK(v[0].u == .25f && v[0].v == .75f);
        CHECK(v[3].x == 4 && v[3].y == 14 && v[6].x == 6);
        bool rejected = false;
        try { triangles(f, "A", 5, 16, 5, 0, 16); }
        catch (const std::runtime_error&) { rejected = true; }
        CHECK(rejected);
    } else if (mode == "event-draw") {
        FontData data;
        for (unsigned id : {65u,0x4e2du,0x4ea7u,0x4ea3u,0x4ea4u}) {
            data.widths[id]=10;
            data.rects[id]={0,0,10,12,0,0};
        }
        const FontMetrics font(data);
        EventStyle style{32,18,16,16,16,22,16,0xff000000,{{'G',0xff00ff00}}};
        Values names{{"[Root.GetFirstName]","A\x10-N"}};
        auto expanded=expand_event("\xa7G[Root.GetFirstName]\xa7!\xa4\xa3" "5\xa3" "A",names);
        auto result=event_geometry(expanded,font,style);
        CHECK(result.widths==std::vector<unsigned>({20,16,32}));
        CHECK(result.quads.size()==5);
        CHECK(result.quads[1].id==0x4e2d && result.quads[1].vertices[0].color==0xff00ff00);
        CHECK(result.quads[2].surface==Surface::gold && result.quads[2].line==1);
        CHECK(result.quads[3].surface==Surface::custom && result.quads[3].id==4);
        CHECK(result.quads[3].vertices[2].u==1 && result.quads[3].vertices[0].color==0xffffffff);
        CHECK(result.quads[4].vertices[0].color==style.base && result.quads[4].vertices[0].x==22);
        auto payload=event_geometry("\x10\xa7N\x10\xa3N\x10\xa4N",font,style);
        CHECK(payload.quads.size()==3 && payload.widths.back()==30);
        for (auto bad : {"\xa7","\xa7?","\xa3","\xa3" "6\xa3","\xa3" "1!"}) {
            try { event_geometry(bad,font,style); }
            catch (const std::runtime_error&) { continue; }
            throw std::runtime_error("accepted malformed markup");
        }
    } else if (mode == "events") {
        Values vars{{"[From.GetFirstName]", "\x10-N"}, {"$TITLE$", "A"}};
        FontMetrics font(Widths{{65,5},{0x4e2d,14}});
        auto event = expand_event("$TITLE$[From.GetFirstName]\\nA\r\n",vars);
        auto lines = wrap_event(event,font,14);
        CHECK(lines.size()==4 && lines[0].width==5 && lines[1].bytes==3);
        CHECK(lines[2].offset==5 && lines[3].bytes==0);
        CHECK(expand_event("\x10[N\x10$N\x10\\n",{}) == "\x10[N\x10$N\x10\\n");
        for (auto bad : {"[unknown]", "$bad", "\x10", "[From.GetFirstName]"}) {
            try { wrap_event(expand_event(bad,vars),font,10); }
            catch (const std::runtime_error&) { continue; }
            throw std::runtime_error("accepted invalid or overwide event");
        }
    } else if (mode == "layout") {
        FontMetrics widths(Widths{{65, 5}, {0x4e41, 14}, {0x2026, 7}});
        auto s = "A\x11PNA"sv;
        for (unsigned n = 0; n <= 24; ++n)
            CHECK(fit(s, widths, n) == (n < 5 ? 0u : n < 19 ? 1u : n < 24 ? 4u : 5u));
        CHECK(fit(s.substr(1), widths, 14) == 3);
        CHECK(fit("A\r\nA", widths, 20) == 1);
        CHECK(fit("A\x10P", widths, 20) == 1);
        CHECK(fit("B", widths, 7) == 1);
    } else throw std::runtime_error("unknown mode");
}

// Compare staged BMFont rectangles to the original CK2 text using the event
// renderer, independently of the Python packing code. DXT3 stores 4-bit alpha.
static void check_tooltips(const std::string& src, const std::string& dst, unsigned size) {
    CHECK(size == 14 || size == 16);
    auto texture = [](const std::string& stem) {
        std::ifstream f(stem+".dds",std::ios::binary);
        return std::string(std::istreambuf_iterator<char>(f), {});
    };
    std::ifstream original(src+".fnt"), packed(dst+".fnt");
    FontMetrics input(read_font(original)), output(read_font(packed));
    auto source = texture(src), result = texture(dst);
    AlphaAtlas from(source), to(result);
    EventStyle style{608,size,from.columns(),from.rows(),16,22,16,0xffffffff,
                     {{'Y',0xffffff00},{'G',0xff00ff00}}};
    auto native = style;
    native.atlasWidth = to.columns();
    native.atlasHeight = to.rows();
    auto render = [&](const EventGeometry& geo, const FontMetrics& font,
                      const AlphaAtlas& atlas, int origin) {
        const int height = int(geo.widths.size()*size);
        std::vector<unsigned char> pixels(style.width*height);
        for (const auto& q : geo.quads) {
            CHECK(q.surface == Surface::text && q.vertices[1].color == geo.quads.front().vertices[1].color);
            const auto& r = font.bounds(q.id);
            for (int y=0; y<r.h; ++y) for (int x=0; x<r.w; ++x) {
                auto a = atlas.alpha(r.x+x,r.y+y)/17;
                if (!a) continue;
                int dx = origin + int(q.vertices[1].x) + x;
                int dy = -int(q.vertices[1].y) + y;
                CHECK(dx>=0 && unsigned(dx)<style.width && dy>=0 && dy<height);
                auto& p = pixels[dy*style.width+dx];
                p = a + (p*(15-a)+7)/15;
            }
        }
        return pixels;
    };
    unsigned n, m, count=0;
    while (std::cin >> n >> m) {
        CHECK(n && n<=4096 && m && m<=64 && std::cin.get()=='\n');
        std::string raw(n,0), encoded(m,0);
        CHECK(std::cin.read(raw.data(),n) && std::cin.read(encoded.data(),m));
        auto a = event_geometry(expand_event(raw,{}),input,style);
        auto b = event_geometry(expand_event(encoded,{}),output,native);
        CHECK(!a.quads.empty() && b.quads.size()==a.widths.size() && a.widths.size()==b.widths.size());
        CHECK(a.quads.front().vertices[1].color == b.quads.front().vertices[1].color);
        CHECK(*std::max_element(a.widths.begin(),a.widths.end())+4 == b.widths.front());
        CHECK(render(a,input,from,2)==render(b,output,to,0));
        ++count;
    }
    CHECK(std::cin.eof() && count==31);
    std::cout << "Tooltip pixel check: size=" << size << " fields=" << count << '\n';
}

int main(int argc, char** argv) try {
    if (argc == 5 && std::string_view(argv[1]) == "tooltip-check") {
        check_tooltips(argv[2],argv[3],std::stoul(argv[4]));
        return 0;
    }
    if (argc == 3 && std::string_view(argv[1]) == "event-rich") {
        std::ifstream input(argv[2]);
        FontMetrics font(read_font(input));
        EventStyle style{416,18,1024,2048,16,22,16,0xff000000,
                         {{'G',0xff18701a},{'R',0xff9a2020},{'Y',0xff9a5e08},{'W',0xffffffff}}};
        std::string row;
        while (std::getline(std::cin,row)) {
            Values vars;
            for (auto scope : {"Root","From"})
                for (auto key : {"GetFirstName","GetTitledFirstName"})
                    vars.emplace(std::string("[")+scope+"."+key+"]","Alexander\x10-N");
            auto geometry=event_geometry(expand_event(row,vars),font,style);
            unsigned gold=0,custom=0;
            for (const auto& q:geometry.quads) {
                gold+=q.surface==Surface::gold;
                custom+=q.surface==Surface::custom;
            }
            for (auto width:geometry.widths) CHECK(width<=style.width);
            std::cout << gold << ' ' << custom << '\n';
        }
        return 0;
    }
    if (argc == 3 && std::string_view(argv[1]) == "event-lines") {
        std::ifstream input(argv[2]);
        FontMetrics font(read_font(input));
        std::string row;
        while (std::getline(std::cin,row)) {
            for (auto name : {"\x10-N", "Alexander", "Alexander\x10-N"}) {
                Values vars{{"[From.GetFirstName]",name},{"[From.GetTitledFirstName]",name}};
                auto text = expand_event(row,vars);
                for (unsigned limit : {120u,320u}) {
                    for (auto line : wrap_event(text,font,limit))
                        std::cout << line.offset << ':' << line.bytes << ':' << line.width << ' ';
                    std::cout << '\n';
                }
            }
        }
        return 0;
    }
    if (argc == 3 && (std::string_view(argv[1]) == "glyph16" || std::string_view(argv[1]) == "mixed16")) {
        std::ifstream fnt(argv[2]);
        auto font = read_font(fnt);
        std::string bytes(std::istreambuf_iterator<char>(std::cin), {});
        AlphaAtlas atlas(bytes);
        auto canvas = std::string_view(argv[1]) == "mixed16"
            ? mixed16(font, atlas) : render16(font, atlas, "\x10-N", 16);
        CHECK(canvas.find_first_not_of(char(0)) != std::string::npos);
        std::cout << canvas;
        return 0;
    }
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
    } else if (mode == "coverage") {
        const FontMetrics font(read_font(std::cin));
        for (unsigned id=0x4e00; id<=0x9fff; ++id) {
            auto resolved = font.resolve(id);
            auto r = font.bounds(id);
            CHECK(r.x >= 0 && r.y >= 0 && r.w >= 0 && r.h >= 0);
            std::cout << id << ' ' << resolved << ' ' << font.advance(id) << '\n';
        }
    } else if (mode == "fallback") {
        const FontMetrics metrics(read_font(std::cin));
        std::cout << metrics.advance(65536) << '\n';
    } else if (mode == "native-index") {
        const FontMetrics font(read_font(std::cin));
        for (unsigned id=0x4e00; id<=0x9fff; ++id) {
            if (!font.contains(id)) continue;
            const auto& r = font.bounds(id);
            std::cout << id << ' ' << r.x << ' ' << r.y << ' ' << r.w << ' ' << r.h
                      << ' ' << r.dx << ' ' << r.dy << ' ' << font.advance(id) << '\n';
        }
    } else if (mode == "metrics") {
        const auto widths = read_font(std::cin);
        const FontMetrics metrics(widths);
        for (const auto& entry : widths.widths)
            std::cout << entry.first << ' ' << metrics.advance(entry.first) << '\n';
    } else test(mode);
    return 0;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
