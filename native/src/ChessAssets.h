#pragma once
#include <Arduino.h>
#include <SdFat.h>
#include "AssetMeta.h"
class ChessAssets {
  SoftSpiDriver<19,23,18> spi;
  SdFat32 sd;
  File32 upload;
  uint32_t received=0, crc=0xffffffff;
  bool mounted=false, active=false;
  static constexpr const char* path="/CHESS/CBURNETT.RG2";
  static constexpr const char* temp="/CHESS/UPLOAD.TMP";
  static uint32_t update(uint32_t c,const uint8_t* p,size_t n){
    while(n--){c^=*p++;for(int k=0;k<8;k++)c=(c>>1)^(0xedb88320u & (0u-(c&1u)));}return c;
  }
  static int nib(char x){return x>='0'&&x<='9'?x-'0':x>='a'&&x<='f'?x-'a'+10:x>='A'&&x<='F'?x-'A'+10:-1;}
  bool inspect(const char* name,uint32_t& out){
    File32 f=sd.open(name,O_RDONLY);if(!f||f.fileSize()!=ASSET_SIZE)return false;
    uint8_t buf[512];uint32_t c=0xffffffff;size_t n=0;while(n<ASSET_SIZE){int got=f.read(buf,min(sizeof(buf),size_t(ASSET_SIZE-n)));if(got<=0)return false;c=update(c,buf,got);n+=got;yield();}
    out=c^0xffffffff;return true;
  }
public:
  // Premultiplied RGBA cache, generated from four independent 2x samples.
  // Flat-background composition is equivalent to compositing at 50x50 then box resolving.
  struct Pixel{uint8_t r,g,b,a;};
  Pixel pieces[12][625]{};
  bool ready=false;
  bool begin(){
    pinMode(5,OUTPUT);digitalWrite(5,HIGH);
    mounted=sd.begin(SdSpiConfig(5,DEDICATED_SPI,SD_SCK_MHZ(0),&spi));
    if(!mounted){Serial.println("ASSET_SD_ERROR");return false;}
    Serial.println("ASSET_SD_MOUNTED");
    load();return true;
  }
  bool load(){
    ready=false;uint32_t c=0;if(!mounted||!inspect(path,c)||c!=ASSET_CRC)return false;
    File32 f=sd.open(path,O_RDONLY);
    uint8_t buf[400];
    for(int p=0;p<12;p++)for(int y=0;y<25;y++){
      if(f.read(buf,sizeof(buf))!=sizeof(buf))return false;
      for(int x=0;x<25;x++){unsigned a=0,r=0,g=0,b=0;for(int dy=0;dy<2;dy++)for(int dx=0;dx<2;dx++){
        auto q=buf+dy*200+(x*2+dx)*4;unsigned alpha=q[3];a+=alpha;r+=q[0]*alpha;g+=q[1]*alpha;b+=q[2]*alpha;}
        pieces[p][y*25+x]={(uint8_t)((r+510)/1020),(uint8_t)((g+510)/1020),(uint8_t)((b+510)/1020),(uint8_t)((a+2)/4)};
      }yield();
    }
    ready=true;Serial.printf("ASSET_READY %lu %08lx\n",(unsigned long)ASSET_SIZE,(unsigned long)ASSET_CRC);return true;
  }
  bool command(const String& s){
    if(!s.startsWith("A"))return false;
    if(s=="AINFO"){uint32_t c=0;if(mounted&&inspect(path,c))Serial.printf("ASSET_INFO %lu %08lx %u\n",(unsigned long)ASSET_SIZE,(unsigned long)c,ready);else Serial.printf("ASSET_MISSING mounted=%u\n",mounted);return true;}
    if(s=="ABEGIN"){
      if(active){upload.close();active=false;}
      if(!mounted){Serial.println("ASSET_ERR mount");return true;}
      if(sd.exists(path)){uint32_t c=0;if(inspect(path,c)&&c==ASSET_CRC){load();Serial.println("ASSET_EXISTS");}else Serial.println("ASSET_ERR existing_file");return true;}
      if(!sd.exists("/CHESS")&&!sd.mkdir("/CHESS")){Serial.println("ASSET_ERR mkdir");return true;}
      if(sd.exists(temp))sd.remove(temp);
      upload=sd.open(temp,O_WRONLY|O_CREAT|O_TRUNC);if(!upload){Serial.println("ASSET_ERR open");return true;}
      received=0;crc=0xffffffff;active=true;Serial.println("ASSET_BEGIN");return true;
    }
    if(s.startsWith("ADATA ")){
      if(!active){Serial.println("ASSET_ERR no_upload");return true;}
      int sep=s.indexOf(' ',6);if(sep<0){Serial.println("ASSET_ERR syntax");return true;}
      unsigned long offset=strtoul(s.substring(6,sep).c_str(),nullptr,10);size_t chars=s.length()-sep-1;
      if(offset!=received||chars==0||chars>512||(chars&1)||received+chars/2>ASSET_SIZE){Serial.println("ASSET_ERR offset");return true;}
      uint8_t buf[256];for(size_t i=0;i<chars/2;i++){int hi=nib(s[sep+1+i*2]),lo=nib(s[sep+2+i*2]);if(hi<0||lo<0){Serial.println("ASSET_ERR hex");return true;}buf[i]=(hi<<4)|lo;}
      if(upload.write(buf,chars/2)!=chars/2){upload.close();active=false;Serial.println("ASSET_ERR write");return true;}
      crc=update(crc,buf,chars/2);received+=chars/2;Serial.printf("ASSET_ACK %lu\n",(unsigned long)received);return true;
    }
    if(s=="AEND"){
      if(!active){Serial.println("ASSET_ERR no_upload");return true;}
      bool sync=upload.sync();upload.close();active=false;
      uint32_t check=0;if(!sync||received!=ASSET_SIZE||(crc^0xffffffff)!=ASSET_CRC||!inspect(temp,check)||check!=ASSET_CRC){Serial.println("ASSET_ERR crc");return true;}
      if(sd.exists(path)||!sd.rename(temp,path)){Serial.println("ASSET_ERR rename");return true;}
      if(!load()){Serial.println("ASSET_ERR reload");return true;}
      Serial.println("ASSET_DONE");return true;
    }
    if(s=="AABORT"){if(active){upload.close();active=false;}Serial.println("ASSET_ABORTED");return true;}
    return false;
  }
};
