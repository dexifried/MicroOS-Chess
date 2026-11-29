#include "src/ChessLocal.h"
#include <iostream>
#include <cassert>
using namespace chesslocal;
long perft(Pos p,int d){if(!d)return 1;long total=0;for(auto m:legal(p))total+=perft(apply(p,m),d-1);return total;}
int main(){auto p=start();assert(perft(p,1)==20);assert(perft(p,2)==400);assert(perft(p,3)==8902);assert(perft(p,4)==197281);auto v=legal(p);auto b=best(p,2);assert(b.f>=0);for(int i=0;i<150;i++){auto a=legal(p);if(a.empty())break;auto m=a[rand()%a.size()];int side=p.turn;p=apply(p,m);assert(!check(p,side));}std::cout<<"PASS: perft 20 400 8902 197281; engine and random legal play\n";}
