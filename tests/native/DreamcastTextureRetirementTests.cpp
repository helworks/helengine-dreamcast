#include "platform/dreamcast/DreamcastRuntimeTexture.hpp"
#include <dc/pvr.h>
#include <vector>
#include <memory>
#include <cstdio>
using namespace helengine::dreamcast;
int main(){
 std::vector<std::uint8_t> bytes(16+128,0);
 bytes[0]='D';bytes[1]='C';bytes[2]='T';bytes[3]='X';bytes[4]=1;bytes[8]=8;bytes[10]=8;bytes[12]=8;
 auto texture=std::unique_ptr<DreamcastRuntimeTexture>(DreamcastRuntimeTexture::CreateFromCooked("cooked/test.dctex",bytes.data(),bytes.size()));
 if(texture->spriteTexture().vram==nullptr || fake_pvr::uploads!=1)return 1;
 fake_pvr::reset();texture->Dispose();
 if(fake_pvr::fences!=std::vector<char>{'T','R','F'} || fake_pvr::frees!=1 || texture->spriteTexture().vram!=nullptr)return 2;
 fake_pvr::reset();texture->Dispose();texture.reset();if(!fake_pvr::fences.empty())return 3;
 texture.reset(DreamcastRuntimeTexture::CreateFromCooked("cooked/test.dctex",bytes.data(),bytes.size()));
 fake_pvr::readyResult=-1;fake_pvr::reset();texture->Dispose();
 if(texture->spriteTexture().vram==nullptr || fake_pvr::frees!=1 || helengine_dreamcast_diagnostics.errorCode!=kDiagnosticErrorSubmission || fake_pvr::fences!=std::vector<char>{'T'})return 4;
 fake_pvr::readyResult=0;fake_pvr::reset();texture->Dispose();
 if(fake_pvr::fences!=std::vector<char>{'T','R','F'} || fake_pvr::frees!=2)return 5;
 std::puts("DC_TEXTURE_RETIREMENT_PASS TA_then_render_then_free=1 timeout_retains_resource=1 explicit_failure=1 idempotent=1");
}
