#pragma once
#include "../audit/atlas.hpp"
#include <cstdio>
#include <memory>
#include "../audit/event_draw.hpp"

// Private to the diagnostic library. No references into CK2-owned font objects.
namespace ck2audit {
struct Face {
    FontMetrics table;
    std::string texture;
};
struct Bank : std::vector<Face> {
    // Diagnostic lookup only. Keep texture selection paired with the resolved ID.
    const Face& source(const Face& primary, unsigned id) const {
        if (primary.table.contains(id)) return primary;
        for (const auto& candidate : *this)
            if (candidate.table.contains(id)) return candidate;
        if (!primary.table.contains(0x2026))
            for (const auto& candidate : *this)
                if (candidate.table.contains(0x2026)) return candidate;
        return primary;
    }
};
static Bank* active_bank = nullptr;

static void load_bank(const std::string& dir) {
    auto bank = std::make_unique<Bank>();
    bank->reserve(6);
    std::unordered_map<std::string,std::string> tips;
    std::vector<unsigned> usage(FontMetrics::capacity);
    unsigned occurrences = 0, distinct = 0, glyphs = 0;
    for (int file=0; file<91; ++file) {
        auto data = read_asset(dir+"/csv-"+std::to_string(file));
        std::string_view text(data);
        bool start = true;
        while (!text.empty()) {
            if (start && text.substr(0,7)=="DLC_dlc") {
                auto key = first_field(text);
                if (key.size()>10 && (key.substr(10)=="_TOOLTIP_INSTANT" ||
                                      key.substr(10)=="_TOOLTIP_DELAYED")) {
                    auto value = first_field(text.substr(key.size()+1));
                    if (!tips.emplace(key,value).second)
                        throw std::runtime_error("duplicate DLC row");
                }
            }
            auto unit = next(text);
            if (unit.truncated) throw std::runtime_error("truncated CSV");
            start = unit.bytes==1 && unit.id=='\n';
            if (unit.id >= 0x4e00 && unit.id <= 0x9fff) {
                if (!usage[unit.id]++) ++distinct;
                ++occurrences;
            }
            text.remove_prefix(unit.bytes);
        }
    }
    if (!distinct) throw std::runtime_error("empty corpus");
    for (auto name : {"14","16","18","24","decorative","map"}) {
        const auto stem = dir+"/zh-hans-"+name;
        std::istringstream stream(read_asset(stem+".fnt"));
        auto data = read_font(stream);
        bank->push_back({FontMetrics(data),read_asset(stem+".dds")});
        const auto& face = bank->back();
        AlphaAtlas atlas(face.texture);

        for (const auto& entry : data.widths) {
            auto r=face.table.bounds(entry.first);
            if (r.x<0 || r.y<0 || r.w<0 || r.h<0 || unsigned(r.x)+r.w>atlas.columns() ||
                unsigned(r.y)+r.h>atlas.rows()) throw std::runtime_error("bad glyph rectangle");
            ++glyphs;
        }
    }
    unsigned index=0;
    for (auto name : {"14","16","18","24","decorative","map"}) {
        const auto& face=bank->at(index++);
        unsigned missing=0, fallback=0, blank=0, recovered=0;
        for (unsigned i=0x4e00; i<=0x9fff; ++i) {
            if (!usage[i]) continue;
            if (!face.table.contains(i)) ++missing;
            const auto& selected=bank->source(face,i);
            if (!selected.table.contains(i)) fallback += usage[i];
            else if (&selected != &face) ++recovered;
            AlphaAtlas atlas(selected.texture);
            auto r=selected.table.bounds(i);
            bool ink=false;
            for (int y=0; y<r.h && !ink; ++y)
                for (int x=0; x<r.w; ++x)
                    if (atlas.alpha(r.x+x,r.y+y)) { ink=true; break; }
            if (!ink) ++blank;
        }
        std::fprintf(stderr,"CK2_BANK face=%s missing=%u recovered=%u fallback=%u blank=%u\n",name,missing,recovered,fallback,blank);
        if (blank) throw std::runtime_error("empty CJK coverage");
    }
    // Exercise the original translations, not the compact native preview.
    if (tips.size()!=148) throw std::runtime_error("unexpected DLC count");
    const auto& face=bank->at(1);
    AlphaAtlas atlas(face.texture);
    EventStyle style{320,20,atlas.columns(),atlas.rows()};
    style.colors={{'Y',0xffffff00},{'G',0xff00ff00},{'R',0xffff0000}};
    unsigned lines=0, quads=0;
    for (const auto& item:tips) {
        auto geometry=event_geometry(expand_event(item.second,{}),face.table,style);
        if (geometry.quads.empty()) throw std::runtime_error("empty DLC text");
        for (auto width:geometry.widths)
            if (width>style.width) throw std::runtime_error("DLC overflow");
        lines+=geometry.widths.size();
        quads+=geometry.quads.size();
    }
    std::fprintf(stderr,"CK2_BANK DLC layout=%zu lines=%u quads=%u\n",tips.size(),lines,quads);
    if (active_bank) throw std::runtime_error("already loaded");
    active_bank=bank.release();
    std::fprintf(stderr,"CK2_BANK ready faces=6 csv=91 glyphs=%u distinct=%u occurrences=%u\n",
                 glyphs,distinct,occurrences);
}

static void release_bank() {
    if (active_bank) {
        delete active_bank;
        active_bank=nullptr;
        std::fprintf(stderr,"CK2_BANK released\n");
    }
}
}
