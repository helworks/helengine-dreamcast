#pragma once
#include <cstdint>
#include <cstddef>
#include <cstring>
#include <cstdlib>
#include <vector>
#define PVR_LIST_OP_POLY 0
#define PVR_LIST_PT_POLY 4
#define PVR_TXRENV_MODULATEALPHA 3
#define PVR_LIST_TR_POLY 2
#define PVR_BINSIZE_0 0
#define PVR_BINSIZE_16 16
#define PVR_CULLING_NONE 0
#define PVR_CULLING_CCW 1
#define PVR_CULLING_CW 2
#define PVR_SHADE_GOURAUD 1
#define PVR_USERCLIP_DISABLE 0
#define PVR_FOG_DISABLE 0
#define PVR_CLRFMT_ARGBPACKED 0
#define PVR_DEPTHCMP_GREATER 4
#define PVR_DEPTHCMP_ALWAYS 7
#define PVR_DEPTHWRITE_ENABLE 0
#define PVR_DEPTHWRITE_DISABLE 1
#define PVR_BLEND_ONE 1
#define PVR_BLEND_ZERO 0
#define PVR_FILTER_BILINEAR 2
#define PVR_UVCLAMP_UV 3
#define PVR_MIPMAP_ENABLE 1
#define PVR_MIPMAP_DISABLE 0
#define PVR_SPECULAR_ENABLE 1
#define PVR_TXRENV_MODULATE 1
#define PVR_PAL_ARGB8888 0
#define PVR_TXRFMT_4BPP_PAL(x) ((x)<<21)
#define PVR_TXRFMT_8BPP_PAL(x) ((x)<<25)
using pvr_ptr_t=void*;
struct alignas(32) pvr_vertex_t {std::uint32_t flags;float x,y,z,u,v;std::uint32_t argb,oargb;};
struct alignas(32) pvr_poly_hdr_t {std::uint32_t words[8];};
struct pvr_poly_cxt_t {
 struct {int culling=0,shading=0,clip_mode=0,specular=0,fog_type=0,color_clamp=0,alpha=0;}gen;
 struct {int color=0,uv=0,modifier=0;}fmt;
 struct {int comparison=0,write=0;}depth;
 struct {int src=0,dst=0,src_enable=0,dst_enable=0;}blend;
 struct {int enable=0,alpha=0,env=0,mipmap=0,uv_clamp=0;void* base=nullptr;}txr;
};
struct pvr_init_params_t {int opb_sizes[5]{};int vertex_buf_size=0,dma_enabled=0,fsaa_enabled=0,autosort_disabled=0,opb_overflow_count=0,vbuf_doublebuf_disabled=0;};
inline pvr_init_params_t pvr_default_params{};
struct pvr_stats_t {std::size_t vtx_buffer_used_max=0;std::uint64_t frame_last_time=0,reg_last_time=0,rnd_last_time=0;};
namespace fake_pvr {
 inline unsigned scenes=0,finishes=0,clears=0,lists=0,frees=0,uploads=0;
 inline int lastList=-1;
 inline int readyResult=0,renderResult=0,bufferBytes=0;
 inline std::vector<pvr_vertex_t> vertices;
 inline std::vector<pvr_poly_hdr_t> headers;
 inline std::vector<char> fences;
 inline void reset(){scenes=finishes=clears=lists=0;vertices.clear();headers.clear();fences.clear();}
}
inline int pvr_init(const pvr_init_params_t* p){fake_pvr::bufferBytes=p->vertex_buf_size;return 0;}
inline int pvr_shutdown(){return 0;}
inline void pvr_set_bg_color(float,float,float){++fake_pvr::clears;}
inline int pvr_wait_ready(){fake_pvr::fences.push_back('T');return fake_pvr::readyResult;}
inline int pvr_wait_render_done(){fake_pvr::fences.push_back('R');return fake_pvr::renderResult;}
inline void pvr_scene_begin(){++fake_pvr::scenes;}
inline int pvr_scene_finish(){++fake_pvr::finishes;return 0;}
inline int pvr_list_begin(int list){fake_pvr::lastList=list;++fake_pvr::lists;return 0;}
inline int pvr_list_finish(){return 0;}
inline void pvr_poly_cxt_col(pvr_poly_cxt_t* p,int){*p={};}
inline void pvr_poly_cxt_txr(pvr_poly_cxt_t* p,int,int,int,int,void* base,int){*p={};p->txr.enable=1;p->txr.base=base;}
inline void pvr_poly_compile(pvr_poly_hdr_t* h,const pvr_poly_cxt_t* p){*h={};h->words[0]=0x80840000;h->words[1]=static_cast<std::uint32_t>(reinterpret_cast<std::uintptr_t>(p->txr.base));h->words[2]=p->depth.comparison;h->words[3]=p->depth.write;h->words[4]=p->gen.culling;h->words[5]=p->txr.env;}
inline int pvr_prim(const void* p,std::size_t size){if(size!=32)return -1;std::uint32_t word=0;std::memcpy(&word,p,4);if(word==0x80840000){pvr_poly_hdr_t h;std::memcpy(&h,p,32);fake_pvr::headers.push_back(h);}else{pvr_vertex_t v;std::memcpy(&v,p,32);fake_pvr::vertices.push_back(v);}return 0;}
inline int pvr_get_stats(pvr_stats_t* p){*p={};return 0;}
inline std::size_t pvr_mem_available(){return 4206152;}
inline std::uint32_t pvr_pack_bump(float,float,float){return 0;}
inline pvr_ptr_t pvr_mem_malloc(std::size_t n){return std::malloc(n);}
inline void pvr_mem_free(pvr_ptr_t p){fake_pvr::fences.push_back('F');++fake_pvr::frees;std::free(p);}
inline void pvr_txr_load(const void*,pvr_ptr_t,std::size_t){++fake_pvr::uploads;}
inline void pvr_set_pal_format(int){}
inline void pvr_set_pal_entry(unsigned,std::uint32_t){}
