#pragma once
struct TestCommand { unsigned cmd,cmd_id,size; };
struct TestChannel { unsigned cmd,base,type,length,loopend,loop,freq,vol,pan; };
constexpr int AICA_CMD_CHAN=1, AICA_CH_CMD_START=2, AICA_CMDSTR_CHANNEL_SIZE=3;
constexpr int AICA_SM_16BIT=0,AICA_SM_8BIT=1;
#define AICA_CMDSTR_CHANNEL(packet,cmd,ch) TestCommand packet[1],*cmd=packet; TestChannel* ch=&testChannel
inline TestChannel testChannel;
inline unsigned testPosition;
inline unsigned snd_get_pos(int){return testPosition;}
inline int snd_sh4_to_aica(TestCommand* cmd,unsigned){testPosition=0;return cmd->cmd_id==5?0:-1;}
inline unsigned snd_mem_malloc(unsigned n){return n==32768?4096:0;}
inline void snd_mem_free(unsigned){}
inline int snd_sfx_chn_alloc(){return 5;}
inline void snd_sfx_chn_free(int){}
inline void snd_sfx_stop(int){}
