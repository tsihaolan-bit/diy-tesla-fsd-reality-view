// Exercise the actual primary-hit path with controlled ray results and two history slots.
struct Params {
  uint4 replayGuide;
  float2 replayPrevJitter;
  float4x4 projInverse, viewInverse, viewMatrix, projectionMatrix, prevViewProjMatrix;
  float4 replayCenter[2], replayPrevious[2], replayHalfId[2];
};
struct Push { float2 jitter; };
static Params frameInfo;
static Push pcRay;
static float2 old;
static float4 result[3];
static uint scenario;
float2 replayHistory(uint slot,uint2 pixel) { result[2]=float4(pixel,slot,1); return scenario==14 && pixel.x==32 ? float2(10,17) : old; }
void storeReplayGuides(uint2 pixel,uint slot,float2 next,float depth,float2 motion,bool valid) {
  result[0]=float4(motion,valid ? 0 : 1,depth);
  result[1]=float4(next,slot,1);
}
#define HYBRID_ENABLED 0
#define NEED_SURFACE_INFO 0
#include "replay_guides.slang"

RWStructuredBuffer<float4> output;
[shader("compute")]
[numthreads(1,1,1)]
void check(uint3 id : SV_DispatchThreadID) {
  uint i=id.x;
  scenario=i;
  pcRay.jitter=float2(0);
  frameInfo.replayPrevJitter=float2(i == 14 ? -0.25 : 0,0);
  float4x4 I=float4x4(1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1);
  frameInfo.viewMatrix=I;
  frameInfo.viewInverse=I;
  frameInfo.projectionMatrix=float4x4(1,0,0,0, 0,1,0,0, 0,0,1,1, 0,0,-1,0);
  frameInfo.projInverse=float4x4(1,0,0,0, 0,1,0,0, 0,0,0,-1, 0,0,1,1);
  float4x4 previous=I;
  if(i==1 || i==8) previous[3][0]=0.625;
  if(i==7) previous[3][0]=100;
  frameInfo.prevViewProjMatrix=mul(previous,frameInfo.projectionMatrix);
  bool tracked=i==2 || i==3 || i==10 || i==11 || i==12;
  frameInfo.replayGuide=uint4(1,tracked ? 1 : 0,1,i==6);
  frameInfo.replayCenter[0]=float4(0,0,9,0);
  frameInfo.replayHalfId[0]=float4(2,2,2,i==10 ? -7 : 7);
  frameInfo.replayPrevious[0]=i==3 ? float4(0,0,9,1.570796327) : float4(-1.25,0,9,0);
  old=float2(10,tracked ? 7 : 0);
  if(i==3) old.x=9;
  if(i==4) old.x=5;
  if(i==5 || i==11) old.y=99;
  if(i==8) old=float2(0,-1);
  if(i==12 || i==13) old.x=10.3;
  writeReplayRayGuides(uint2(31,31),float2(64,64),float3(0,0,10),tracked ? 4 : 0,i!=8 && i!=9,i==8);
  for(uint j=0;j<3;++j) output[i*3+j]=result[j];
}
