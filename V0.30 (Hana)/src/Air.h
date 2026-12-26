#pragma once
#include <array>
#include <cmath>
#include <stdexcept>
namespace blue::physics {
using AirVector=std::array<double,3>;
inline double validAirDrag(double drag) {
    if (!std::isfinite(drag) || drag<0 || drag>1e6)
        throw std::invalid_argument("Air drag coefficient must be in [0, 1000000] per second.");
    return drag;
}
struct AirMotion { AirVector velocity{}, displacement{}; };
// Exact solution to dv/dt = acceleration + drag*(wind-v) for one
// constant-input interval. Stable series for near-zero drag; no overshoot.
inline AirMotion airAdvance(AirVector velocity,AirVector acceleration,AirVector wind,double drag,double dt) {
    AirMotion result;
    const double d=drag*dt;
    double alpha,phi,loss,psi;
    if (d<1e-4) {
        const double factor=.5-d/6+d*d/24-d*d*d/120;
        alpha=-std::expm1(-d);
        loss=dt*d*factor;
        phi=dt-loss;
        psi=dt*dt*factor;
    } else {
        alpha=-std::expm1(-d);
        phi=alpha/drag;
        loss=dt-phi;
        psi=loss/drag;
    }
    for(int i=0;i<3;++i) {
        result.velocity[i]=velocity[i]*(1-alpha)+wind[i]*alpha+acceleration[i]*phi;
        result.displacement[i]=velocity[i]*phi+wind[i]*loss+acceleration[i]*psi;
    }
    return result;
}
}
