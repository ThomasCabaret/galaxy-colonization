"""Event-driven colonization on individual moving stellar systems.

No display voxel enters the physical dynamics. Flights, maturation, production
and death clocks are exact events. Only discovery of new moving encounters is
polled; encounter_check_yr is a numerical parameter to converge separately.
"""
from collections import Counter
import heapq
import json
import math
import time

import numpy as np
from scipy.spatial import cKDTree

from ..engine import Frame
from ..earth import PC_TO_LY,LOCAL_RADIUS_LY
from . import STELLAR_MODEL_VERSION
from .config import StellarConfig
from .world import StellarWorld
from .flight import feasible_intercepts

EMPTY,IMMATURE,PRODUCTIVE,DORMANT=0,1,2,3
DEATH,ARRIVAL,MATURE,LAUNCH,POLL=0,1,2,3,4


class StellarEngine:
    device="CPU · événements stellaires / cKDTree"
    model_version=STELLAR_MODEL_VERSION

    def __init__(self,config,world=None,initial_indices=None):
        self.config=config.validate()
        c=self.config
        self.world=(world or StellarWorld.generate(c)).validate(c)
        self.count=c.target_count
        self.periodic=c.boundary=="periodic"
        self.speed=c.speed_c*306601.394
        self.radius=c.range_ly/PC_TO_LY
        self.max_flight=self.radius/self.speed
        self.vmax=float(np.linalg.norm(self.world.velocities,axis=1).max())
        self.eligible=np.ones(self.count,bool) if not c.allowed_types else np.isin(self.world.groups,c.allowed_types)
        if not self.eligible.any():
            raise ValueError("Aucune cible de catégorie autorisée dans cette réalisation")
        self.rng={name:np.random.default_rng(np.random.SeedSequence([c.seed,tag]))
                  for name,tag in (("death",2001),("launch",2002),("trait",2003),("mission",2004),("target",2005))}
        ranks=np.random.default_rng(np.random.SeedSequence([c.seed,1003])).permutation(self.count)
        self.ranks=np.empty(self.count,np.int64)
        self.ranks[ranks]=np.arange(self.count)
        self.site_trait=self.rng["trait"].random(self.count)<c.colonizing_probability
        self.status=np.zeros(self.count,np.int8)
        self.episode=np.zeros(self.count,np.int64)
        self.pending=np.zeros(self.count,np.int32)
        self.stock=np.full(self.count,c.initial_resource,np.float64)
        self.stock_time=np.zeros(self.count)
        self.ready=np.full(self.count,math.inf)
        self.queued=np.full(self.count,math.inf)
        self.launch_token=np.zeros(self.count,np.int64)
        self.blocked=np.zeros(self.count,np.int8)
        self.last_settlement=np.full(self.count,-math.inf)
        self.last_contact=np.full(self.count,-math.inf)
        self.empty_since=np.zeros(self.count)
        self.visits=np.zeros(self.count,np.int64)
        self.blocked_sources=set()
        self.queue=[]
        self.missions={}
        self.serial=0
        self.mission_serial=0
        self.poll_due=math.inf
        self.time_myr=0.0
        self.step_index=0
        self.last_step_ms=0.0
        self.metrics_history=[]
        self.counters=Counter()
        self.occupied_count=0
        self.occupied_integral=0.0
        self.eligible_integral=0.0
        self.integral_time=0.0
        self._eligible_occupied=0
        self._rebuild_index()
        if initial_indices is None:
            choices=np.flatnonzero(self.eligible)
            if c.initial_group>=0:
                choices=np.flatnonzero(self.world.groups==c.initial_group)
            if c.initial_mode=="half_space":
                initial_indices=choices[self.world.positions[choices,0]<0]
            elif c.initial_mode=="fraction":
                size=round(c.initial_fraction*len(choices))
                initial_indices=np.random.default_rng(np.random.SeedSequence([c.seed,1002])).choice(choices,size,replace=False)
            else:
                if c.initial_systems>len(choices):
                    raise ValueError("Population initiale supérieure au nombre de systèmes admissibles")
                order=np.argsort(np.linalg.norm(self.world.positions[choices],axis=1),kind="stable")
                initial_indices=choices[order[:c.initial_systems]]
        self.initial_indices=np.asarray(initial_indices,dtype=np.int64)
        if len(np.unique(self.initial_indices))!=len(self.initial_indices) or ((self.initial_indices<0)|(self.initial_indices>=self.count)).any():
            raise ValueError("Indices des fondateurs invalides")
        for i in sorted(self.initial_indices,key=lambda x:self.ranks[x]):
            self._settle(int(i),force_colonizer=True)
        self.advance(0.0)

    def _rebuild_index(self):
        positions=self.world.at(self.time_myr,periodic=self.periodic)
        self.index=cKDTree(positions+self.world.box/2 if self.periodic else positions,
                          boxsize=self.world.box if self.periodic else None)
        self.index_time=self.time_myr

    def _push(self,when,kind,node=-1,token=0,extra=-1):
        if not math.isfinite(when):
            return
        if when<self.time_myr-1e-12:
            raise RuntimeError("Événement programmé dans le passé")
        self.serial+=1
        rank=int(self.ranks[node]) if kind==LAUNCH else self.serial
        heapq.heappush(self.queue,(max(when,self.time_myr),kind,rank,self.serial,node,token,extra))

    def _schedule_launch(self,i,when):
        if when>=self.queued[i]:
            return
        self.launch_token[i]+=1
        self.queued[i]=when
        self._push(when,LAUNCH,i,int(self.launch_token[i]))

    def _block(self,i,reason):
        self.blocked[i]=reason
        if reason==1:
            self.blocked_sources.add(i)
            if self.vmax>0 and not math.isfinite(self.poll_due):
                self.poll_due=self.time_myr+self.config.encounter_check_yr/1e6
                self._push(self.poll_due,POLL)
        else:
            self.blocked_sources.discard(i)

    def _integrate(self):
        dt=self.time_myr-self.integral_time
        self.occupied_integral+=dt*self.occupied_count
        self.eligible_integral+=dt*self._eligible_occupied
        self.integral_time=self.time_myr

    def occupation_integral(self,eligible_only=True):
        value=self.eligible_integral if eligible_only else self.occupied_integral
        number=self._eligible_occupied if eligible_only else self.occupied_count
        return value+(self.time_myr-self.integral_time)*number

    def _resource_at(self,i):
        c=self.config
        renew=0.0 if c.recovery_myr==0 else 1/c.recovery_myr
        drain=0.0 if c.depletion_myr==0 or self.status[i]!=PRODUCTIVE else 1/c.depletion_myr
        rate=renew+drain
        if rate==0:
            return float(self.stock[i])
        equilibrium=renew/rate
        return equilibrium+(self.stock[i]-equilibrium)*math.exp(-rate*(self.time_myr-self.stock_time[i]))

    def _touch_resource(self,i):
        self.stock[i]=self._resource_at(i)
        self.stock_time[i]=self.time_myr

    def _cadence(self):
        value=self.config.launch_interval_yr/1e6
        return value if self.config.launch_clock=="periodic" else float(self.rng["launch"].exponential(value))

    def _settle(self,i,force_colonizer=False):
        if self.status[i]!=EMPTY:
            return
        self._integrate()
        self._touch_resource(i)
        self.occupied_count+=1
        self._eligible_occupied+=int(self.eligible[i])
        self.episode[i]+=1
        self.last_settlement[i]=self.last_contact[i]=self.time_myr
        self.empty_since[i]=math.inf
        self.visits[i]+=1
        self.counters["settlement_events"]+=1
        colonizer=bool(self.site_trait[i])
        if self.config.trait_scope=="episode":
            colonizer=bool(self.rng["trait"].random()<self.config.colonizing_probability)
        if force_colonizer:
            colonizer=True
        self.status[i]=IMMATURE if colonizer else DORMANT
        if self.config.lifetime_myr>0:
            life=self.config.lifetime_myr
            if self.config.lifetime_law=="exponential":
                life=float(self.rng["death"].exponential(life))
            self._push(self.time_myr+life,DEATH,i,int(self.episode[i]))
        if colonizer:
            self._push(self.time_myr+self.config.maturation_yr/1e6,MATURE,i,int(self.episode[i]))

    def _query(self,position,broad):
        point=position+self.world.box/2 if self.periodic else position
        return np.asarray(sorted(self.index.query_ball_point(point,broad)),dtype=np.int64)

    def _wake_near(self,target):
        if not self.blocked_sources or self.status[target]!=EMPTY or (self.config.reserve_targets and self.pending[target]):
            return
        broad=self.radius+2*self.vmax*self.max_flight+self.vmax*(self.time_myr-self.index_time)
        ids=self._query(self.world.at(self.time_myr,target,self.periodic),broad*(1+1e-12))
        for i in ids:
            i=int(i)
            if self.blocked[i]==1 and self.status[i]==PRODUCTIVE and self.ready[i]<=self.time_myr:
                self._schedule_launch(i,self.time_myr)

    def _poll_encounters(self):
        """Batch broad-phase discovery; exact intercepts remain in _try_launch.

        A tree of currently available targets avoids re-running a Python search
        for every isolated source at every discovery check.
        """
        if not self.blocked_sources:
            return
        available=self.eligible&(self.status==EMPTY)
        if self.config.reserve_targets:
            available &= self.pending==0
        targets=np.flatnonzero(available)
        if not len(targets):
            return
        sources=np.array(sorted(self.blocked_sources,key=lambda x:self.ranks[x]),dtype=np.int64)
        sources=sources[(self.status[sources]==PRODUCTIVE)&(self.ready[sources]<=self.time_myr)]
        if not len(sources):
            return
        positions=self.world.at(self.time_myr,periodic=self.periodic)
        offset=self.world.box/2 if self.periodic else 0
        tree=cKDTree(positions[targets]+offset,boxsize=self.world.box if self.periodic else None)
        broad=(self.radius+2*self.vmax*self.max_flight)*(1+1e-12)
        counts=tree.query_ball_point(positions[sources]+offset,broad,return_length=True)
        for source in sources[counts>0]:
            self._schedule_launch(int(source),self.time_myr)

    def _try_launch(self,i):
        if self.status[i]!=PRODUCTIVE:
            return
        if self.ready[i]>self.time_myr:
            self._schedule_launch(i,float(self.ready[i]))
            return
        c=self.config
        self._touch_resource(i)
        cost=0.0
        if c.launch_cost>0:
            efficiency=self.world.efficiency[i]
            cost=c.launch_cost/efficiency if efficiency>0 else math.inf
            if self.stock[i]+1e-14<cost:
                self._block(i,2)
                renew=0 if c.recovery_myr==0 else 1/c.recovery_myr
                drain=0 if c.depletion_myr==0 else 1/c.depletion_myr
                if renew+drain>0:
                    equilibrium=renew/(renew+drain)
                    if equilibrium>cost:
                        wait=-math.log((equilibrium-cost)/(equilibrium-self.stock[i]))/(renew+drain)
                        self._schedule_launch(i,self.time_myr+max(wait,1e-12))
                return
        source_speed=float(np.linalg.norm(self.world.velocities[i]))
        broad=self.radius+(self.vmax+source_speed)*self.max_flight+self.vmax*(self.time_myr-self.index_time)
        candidates=self._query(self.world.at(self.time_myr,i,self.periodic),broad*(1+1e-12))
        mask=(candidates!=i)&self.eligible[candidates]&(self.status[candidates]==EMPTY)
        if c.reserve_targets:
            mask &= self.pending[candidates]==0
        candidates=candidates[mask]
        ids,durations=feasible_intercepts(self.world.positions,self.world.velocities,candidates,i,self.time_myr,
                                         self.world.box,self.periodic,self.speed,self.max_flight)
        self.counters["target_searches"]+=1
        if len(ids)==0:
            self._block(i,1)
            return
        selected=int(np.argmin(durations)) if c.targeting=="nearest_intercept" else int(self.rng["target"].integers(len(ids)))
        target=int(ids[selected]); duration=float(durations[selected])
        self._block(i,0)
        self.stock[i]=max(0.0,self.stock[i]-cost)
        self.mission_serial+=1
        success=c.mission_success>=1 or (c.mission_success>0 and self.rng["mission"].random()<c.mission_success)
        self.missions[self.mission_serial]=dict(source=i,target=target,depart=self.time_myr,
                                              arrival=self.time_myr+duration,success=bool(success))
        self.pending[target]+=1
        self.counters["launches"]+=1
        self._push(self.time_myr+duration,ARRIVAL,target,extra=self.mission_serial)
        self.ready[i]=self.time_myr+self._cadence()
        self._schedule_launch(i,float(self.ready[i]))

    def advance(self,to_time):
        if not math.isfinite(to_time) or to_time<self.time_myr:
            raise ValueError("Date finale finie et croissante requise")
        to_time=float(to_time)
        while self.queue and self.queue[0][0]<=to_time:
            when,kind,rank,serial,i,token,extra=heapq.heappop(self.queue)
            self.time_myr=when
            if kind==DEATH:
                if token!=self.episode[i] or self.status[i]==EMPTY:
                    continue
                self._integrate(); self._touch_resource(i)
                self.occupied_count-=1
                self._eligible_occupied-=int(self.eligible[i])
                self.status[i]=EMPTY
                self.empty_since[i]=when
                self.ready[i]=self.queued[i]=math.inf
                self.launch_token[i]+=1
                self._block(i,0)
                self.counters["deaths"]+=1
                self._wake_near(i)
            elif kind==ARRIVAL:
                mission=self.missions.pop(extra,None)
                if mission is None:
                    continue
                self.pending[i]-=1
                if mission["success"]:
                    self.last_contact[i]=when
                    self.counters["successful_arrivals"]+=1
                    if self.status[i]==EMPTY:
                        self._settle(i)
                    else:
                        self.visits[i]+=1
                        self.counters["redundant_arrivals"]+=1
                else:
                    self.counters["failed_missions"]+=1
                    self._wake_near(i)
            elif kind==MATURE:
                if token!=self.episode[i] or self.status[i]!=IMMATURE:
                    continue
                self._touch_resource(i)
                self.status[i]=PRODUCTIVE
                self.ready[i]=when+(self._cadence() if self.config.first_launch_wait else 0)
                self._schedule_launch(i,float(self.ready[i]))
            elif kind==LAUNCH:
                if token!=self.launch_token[i]:
                    continue
                self.queued[i]=math.inf
                self._try_launch(i)
            elif kind==POLL:
                self.poll_due=math.inf
                self._rebuild_index()
                self._poll_encounters()
                # Launch events re-arm polling only if still blocked. A poll
                # that finds no ready sources may nevertheless need to recur.
                if self.blocked_sources:
                    self.poll_due=when+self.config.encounter_check_yr/1e6
                    self._push(self.poll_due,POLL)
        self.time_myr=to_time

    def step(self,count=1):
        if type(count) is not int or count<0:
            raise ValueError("Nombre de pas entier positif ou nul requis")
        start=time.perf_counter()
        for _ in range(count):
            self.step_index+=1
            self.advance(self.time_myr+self.config.dt_myr)
        self.last_step_ms=(time.perf_counter()-start)*1000/max(1,count)

    def require_resolved(self):
        # No physical mesh exists. Sampling size and encounter polling still
        # require convergence; a render-grid condition would be meaningless.
        return None

    def metrics(self):
        c=self.config
        occupied=self.status!=EMPTY
        eligible_count=int(self.eligible.sum())
        visited=self.last_settlement>=0
        resources=np.array([self._resource_at(i) for i in range(self.count)])
        covered=bool(self.time_myr>=c.evidence_horizon_myr)
        result=dict(model=STELLAR_MODEL_VERSION,time_myr=self.time_myr,steps=self.step_index,
                    population_representation="individual",occupation_interpretation="individual inhabited systems",
                    systems=self.count/c.suitable_fraction,suitable=eligible_count,
                    resolved_targets=self.count,occupied=int(occupied.sum()),
                    occupied_fraction=float(np.count_nonzero(occupied&self.eligible)/eligible_count),
                    ever_fraction=float(np.count_nonzero(visited&self.eligible)/eligible_count),
                    resource_fraction=float(resources[self.eligible].mean()),
                    productive=int(np.count_nonzero(self.status==PRODUCTIVE)),
                    immature=int(np.count_nonzero(self.status==IMMATURE)),
                    dormant=int(np.count_nonzero(self.status==DORMANT)),
                    targeted=int(np.count_nonzero(self.pending)),inflight=len(self.missions),
                    counters=dict(self.counters),step_ms=self.last_step_ms,
                    encounter_check_yr=c.encounter_check_yr,physical_mesh=False,spatial_resolution_ok=True,
                    evidence_horizon_myr=c.evidence_horizon_myr,evidence_window_covered=covered,
                    fraction_uninhabited_for_horizon=float(np.count_nonzero((~occupied)&self.eligible&(self.empty_since<=self.time_myr-c.evidence_horizon_myr))/eligible_count) if covered else None,
                    fraction_no_contact_for_horizon=float(np.count_nonzero(self.eligible&(self.last_contact<=self.time_myr-c.evidence_horizon_myr))/eligible_count) if covered else None,
                    model_warnings=["Référence locale stochastique : convergence en taille, cadence de rencontres et graines à vérifier. Aucune réplication complète publiée certifiée."])
        positions=self.world.at(self.time_myr,periodic=self.periodic)
        observer=np.array([8200,0,0])-np.array(c.center_pc)
        inside=bool(np.all((observer>=-self.world.box/2)&(observer<self.world.box/2)))
        delta=positions-observer
        if self.periodic and inside:
            delta-=self.world.box*np.floor(delta/self.world.box+.5)
        distances=np.linalg.norm(delta,axis=1)
        nearest=float(distances[occupied].min()*PC_TO_LY) if occupied.any() and inside else None
        local_radius=LOCAL_RADIUS_LY/PC_TO_LY
        local_ok=inside and bool(np.all(np.abs(observer)+local_radius<=self.world.box/2))
        local=distances<=local_radius
        local_count=int(np.count_nonzero(local&occupied)) if local_ok else None
        local_capacity=int(np.count_nonzero(local&self.eligible)) if local_ok else 0
        result.update(solar_in_domain=inside,earth_distance_definition="individual positions",
                      earth_nearest_min_ly=nearest,earth_nearest_max_ly=nearest,
                      earth_local_diameter_ly=2*LOCAL_RADIUS_LY,earth_metrics_resolution_pc=0.0,
                      earth_local_colonies=local_count,
                      earth_local_density_per_1000_ly3=local_count/(4/3*math.pi*LOCAL_RADIUS_LY**3)*1000 if local_ok else None,
                      earth_local_occupied_fraction=local_count/local_capacity if local_ok and local_capacity else None,
                      earth_local_coverage=1.0 if local_ok else 0.0,
                      solar_occupied_fraction=local_count/local_capacity if local_ok and local_capacity else 0.0)
        return result

    def snapshot(self):
        c=self.config
        n=c.render_cells
        positions=self.world.at(self.time_myr,periodic=self.periodic)
        bins=np.floor((positions/self.world.box+.5)*n).astype(np.int64)
        inside=np.all((bins>=0)&(bins<n),axis=1)
        linear=bins[inside,0]+n*(bins[inside,1]+n*bins[inside,2])
        size=n**3
        eligible=self.eligible[inside]
        occupied=(self.status[inside]!=EMPTY)
        visited=self.last_settlement[inside]>=0
        k=np.bincount(linear,weights=eligible.astype(float),minlength=size)
        a=np.bincount(linear,weights=(occupied&eligible).astype(float),minlength=size)
        b=np.bincount(linear,weights=(visited&eligible).astype(float),minlength=size)
        resources=np.array([self._resource_at(i) for i in range(self.count)])[inside]
        stock=np.bincount(linear,weights=resources*eligible,minlength=size)
        density=np.bincount(linear,minlength=size)/c.suitable_fraction
        volume=np.zeros((size,4),np.float32)
        volume[:,0]=np.log1p(density)
        np.divide(a,k,out=volume[:,1],where=k>0)
        np.divide(stock,k,out=volume[:,2],where=k>0)
        np.divide(b,k,out=volume[:,3],where=k>0)
        metrics=self.metrics()
        metrics["outside_display_targets"]=int(np.count_nonzero(~inside))
        self.metrics_history.append(metrics)
        return Frame(self.time_myr,volume.reshape(n,n,n,4).astype(np.float16),metrics)

    _arrays=("status","episode","pending","stock","stock_time","ready","queued","launch_token",
             "blocked","last_settlement","last_contact","empty_since","visits","site_trait","ranks")

    def checkpoint(self,path):
        meta=dict(model=STELLAR_MODEL_VERSION,config=self.config.to_dict(),time=self.time_myr,
                  steps=self.step_index,serial=self.serial,mission_serial=self.mission_serial,
                  poll_due=self.poll_due,queue=self.queue,missions=self.missions,counters=dict(self.counters),
                  occupied_count=self.occupied_count,eligible_occupied=self._eligible_occupied,
                  occupied_integral=self.occupied_integral,eligible_integral=self.eligible_integral,
                  integral_time=self.integral_time,initial_indices=self.initial_indices.tolist(),
                  rng={key:value.bit_generator.state for key,value in self.rng.items()},history=self.metrics_history)
        arrays={name:getattr(self,name) for name in self._arrays}
        with open(path,"wb") as stream:
            np.savez_compressed(stream,metadata=json.dumps(meta),world_positions=self.world.positions,
                                world_velocities=self.world.velocities,world_box=self.world.box,
                                world_groups=self.world.groups,world_efficiency=self.world.efficiency,**arrays)

    @classmethod
    def restore(cls,path):
        with np.load(path,allow_pickle=False) as data:
            meta=json.loads(str(data["metadata"]))
            if meta.get("model")!=STELLAR_MODEL_VERSION:
                raise ValueError("Version de checkpoint stellaire incompatible")
            c=StellarConfig.from_dict(meta["config"])
            world=StellarWorld(data["world_positions"],data["world_velocities"],data["world_box"],data["world_groups"],data["world_efficiency"])
            e=cls(c,world,meta["initial_indices"])
            for name in e._arrays:
                value=data[name]
                if value.shape!=(e.count,) or np.issubdtype(value.dtype,np.floating) and np.isnan(value).any():
                    raise ValueError(f"Tableau de checkpoint invalide : {name}")
                setattr(e,name,value.copy())
            e.time_myr=float(meta["time"]); e.step_index=int(meta["steps"])
            if not math.isfinite(e.time_myr) or e.time_myr<0 or e.step_index<0 or (e.status<0).any() or (e.status>DORMANT).any() or (e.pending<0).any() or (e.stock<0).any() or (e.stock>1).any():
                raise ValueError("Bornes du checkpoint stellaire invalides")
            e.serial=int(meta["serial"]); e.mission_serial=int(meta["mission_serial"])
            e.poll_due=float(meta["poll_due"])
            e.queue=[tuple(event) for event in meta["queue"]]
            heapq.heapify(e.queue)
            e.missions={int(k):v for k,v in meta["missions"].items()}
            if int(e.pending.sum())!=len(e.missions):
                raise ValueError("Réservations de checkpoint incompatibles")
            e.counters=Counter(meta["counters"])
            e.occupied_count=int(meta["occupied_count"]); e._eligible_occupied=int(meta["eligible_occupied"])
            if e.occupied_count!=np.count_nonzero(e.status) or e._eligible_occupied!=np.count_nonzero((e.status!=EMPTY)&e.eligible):
                raise ValueError("Comptages de checkpoint incompatibles")
            e.occupied_integral=float(meta["occupied_integral"]); e.eligible_integral=float(meta["eligible_integral"])
            e.integral_time=float(meta["integral_time"])
            for name,state in meta["rng"].items():
                e.rng[name].bit_generator.state=state
            e.blocked_sources=set(int(i) for i in np.flatnonzero(e.blocked==1))
            e.metrics_history=meta.get("history",[])
            e._rebuild_index()
            return e
