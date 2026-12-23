// P08 NavReadyPCG (showcase) - grows the Showcase's forest cell by cell and shows when each cell's navigation is ready. Media only.

#pragma once

#include "GameFramework/Actor.h"
#include "NavReadyCell.h"
#include "NRShowcaseDirector.generated.h"

class ANRCellActor;
class APlayerController;
class UAnimSequence;
class UCameraComponent;
class UCanvas;
class UInstancedStaticMeshComponent;
class UMaterialInstanceDynamic;
class UMaterialInterface;
class UNavReadyCellComponent;
class UPCGGraph;
class UPointLightComponent;
class USkeletalMeshComponent;
class UStaticMesh;
class UStaticMeshComponent;

/** Copies of one mesh standing around the cells: scenery of the map, never part of a cell and never collidable. */
USTRUCT()
struct FNRShowcaseScatter
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, Category = "Scatter")
	TObjectPtr<UStaticMesh> Mesh;

	UPROPERTY(EditAnywhere, Category = "Scatter")
	TArray<FTransform> Places;
};

/** One cell of the trail: the project's own cell actor, and what the Showcase draws for it. */
USTRUCT()
struct FNRShowcaseCell
{
	GENERATED_BODY()

	/** The benchmark's cell actor: PCG fills it at runtime, NavReady tracks it. Null until its turn. */
	UPROPERTY(Transient)
	TObjectPtr<ANRCellActor> Actor;

	/** The painted points: a grid over the cell's ground, one instance per point. */
	UPROPERTY(Transient)
	TObjectPtr<UInstancedStaticMeshComponent> Points;

	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> PointsMaterial;

	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> LampMaterial;

	UPROPERTY(Transient)
	TObjectPtr<UPointLightComponent> LampLight;

	/** What PCG placed in this cell. Its materials read how far it is sunk into the ground from custom primitive data. */
	UPROPERTY(Transient)
	TArray<TObjectPtr<UInstancedStaticMeshComponent>> Content;

	/** The cell's box on the ground, and the area its points cover (the box and its half of the trail). */
	FVector Centre = FVector::ZeroVector;
	FBox2D Area = FBox2D(ForceInit);

	/** Schedule time at which the cell is created, and the time its picture starts from (its content exists). */
	double DueTime = 0.0;
	double ShownFrom = -1.0;

	bool bContentFound = false;
	bool bReady = false;
	bool bPointsStale = false;       // the navmesh under it may have changed since its points were read
	bool bPointsRead = false;
	bool bGrown = false;

	/** This run's own time from "PCG finished" to "navigation tiles rebuilt", in ms. */
	double ReadyMs = 0.0;
};

/**
 * The Showcase map holds exactly one. It lays 12 cells along a forest trail and creates them one after the other. Each is
 * the benchmark's own ANRCellActor: PCG's runtime scheduler generates it, and NavReady commits it, waits for its
 * navmesh tiles and reports it ready, with the project's code unchanged. bNavReady false is the benchmark's baseline B0
 * (the content is navigation-visible as it spawns), true is NavReady (NR).
 *
 * What it draws, from that live state: a point for every 45 cm of a cell's ground. Amber: the cell has new content, and
 * its navigation is not ready. Red: a point the old navmesh still calls walkable although something stands there now.
 * Green: read back from the rebuilt navmesh after NavReady reported the cell ready. A lamp at the trail does the same.
 *
 * The real wait is one or two frames, too short to see, so the picture holds each step for HoldSeconds. That is a
 * display delay only. The hiker walks a fixed line and is scenery: the project has no AI agents.
 *
 * A Level Sequence keys the Interp properties; a new CueSerial starts the forest again. Command line, for a live take:
 *   -NRShowcaseLive         use this actor's camera and draw the status lines
 *   -NRShowcaseCycle=SEC    the forest grows again every SEC seconds (22)
 *   -NRShowcaseSwitch=N     cycles 0..N-1 run B0, later ones NavReady (2). 0: NavReady only; a large N: B0 only
 * To save GPU time in a live take only; the cells' own content is never thinned:
 *   -NRShowcasePlants=S     share of the undergrowth around the cells that is planted, 0 to 1 (1)
 *   -NRShowcaseTrees=S      share of the trees and large rocks around the cells that is planted (1)
 *   -NRShowcaseReach=CM     nothing around the cells is planted further than this from the camera's nearest point (0: no limit)
 *   -NRShowcaseNoPlantShadows   ferns, grass and twigs cast no shadow
 *   -NRShowcaseSway=CM      plants around the cells further away than this don't sway (6000)
 * The live values are this run's own and illustrative; every result of the project comes from the benchmark batches.
 */
UCLASS()
class ANRShowcaseDirector : public AActor
{
	GENERATED_BODY()

public:
	ANRShowcaseDirector();

	//~ Begin AActor
	virtual void Tick(float DeltaSeconds) override;
	//~ End AActor

protected:
	//~ Begin AActor
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	//~ End AActor

	// --- Keyed by the Level Sequences ---
	UPROPERTY(EditAnywhere, Interp, Category = "Showcase")
	int32 CueSerial = 0;

	/** Schedule time of the first frame shown (s). Cell k is created at k x CellInterval. */
	UPROPERTY(EditAnywhere, Interp, Category = "Showcase")
	float CueTime = 0.f;

	/** How long the frames before the first one shown last (s). */
	UPROPERTY(EditAnywhere, Interp, Category = "Showcase")
	float WarmupSeconds = 0.f;

	/** False: B0, uncoordinated. True: NavReady. */
	UPROPERTY(EditAnywhere, Interp, Category = "Showcase")
	bool bNavReady = true;

	/** Strength of the painted points (0: none). */
	UPROPERTY(EditAnywhere, Interp, Category = "Showcase")
	float MarkingStrength = 1.f;

	UPROPERTY(EditAnywhere, Interp, Category = "Showcase")
	float CellInterval = 1.4f;

	/** Where the hiker is on the trail (X) at the first frame shown. Beyond +-HikerLimit: no hiker. */
	UPROPERTY(EditAnywhere, Interp, Category = "Showcase")
	float HikerX = 1.0e6f;

	// --- Set by the scene script ---
	/** Side of a cell's square on the ground (cm). */
	UPROPERTY(EditAnywhere, Category = "Showcase|Layout")
	float CellSize = 1976.f;

	/** Cells on each side of the trail. */
	UPROPERTY(EditAnywhere, Category = "Showcase|Layout")
	int32 Columns = 6;

	/** From the trail's centre line to a cell's inner edge (cm). */
	UPROPERTY(EditAnywhere, Category = "Showcase|Layout")
	float TrailHalfWidth = 300.f;

	/** The trail's centre line: Y = TrailSwing x sin(X / TrailWave). */
	UPROPERTY(EditAnywhere, Category = "Showcase|Layout")
	float TrailSwing = 300.f;

	UPROPERTY(EditAnywhere, Category = "Showcase|Layout")
	float TrailWave = 3000.f;

	/** What PCG spawns: one entry is one equal share, so a mesh listed twice is twice as common. */
	UPROPERTY(EditAnywhere, Category = "Showcase|Content")
	TArray<TObjectPtr<UStaticMesh>> CellMeshes;

	/** PCG's sampling lattice and jitter (cm), and the scale range. */
	UPROPERTY(EditAnywhere, Category = "Showcase|Content")
	float Spacing = 200.f;

	UPROPERTY(EditAnywhere, Category = "Showcase|Content")
	float Jitter = 80.f;

	UPROPERTY(EditAnywhere, Category = "Showcase|Content")
	int32 BaseSeed = 1;

	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	TObjectPtr<UMaterialInterface> PointsBase;

	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	TObjectPtr<UStaticMesh> PostMesh;

	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	TObjectPtr<UMaterialInterface> PostMaterial;

	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	TObjectPtr<UMaterialInterface> LampBase;

	/** The forest around the cells. */
	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	TArray<FNRShowcaseScatter> Scatter;

	/** Plants further from the camera than this don't sway (cm; 0: all do). */
	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	int32 SwayDistance = 6000;

	/** Brightness of a lamp's light on the ground (candela). */
	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	float LampCandela = 40.f;

	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	TObjectPtr<UAnimSequence> WalkAnim;

	/** Seconds the picture holds between "the content is there" and "navigation is ready". */
	UPROPERTY(EditAnywhere, Category = "Showcase|Art")
	float HoldSeconds = 2.2f;

	/** The live camera's path along the trail (out and back once per cycle) and what it looks at. */
	UPROPERTY(EditAnywhere, Category = "Showcase|Live")
	FVector LiveFrom = FVector::ZeroVector;

	UPROPERTY(EditAnywhere, Category = "Showcase|Live")
	FVector LiveTo = FVector::ZeroVector;

	UPROPERTY(EditAnywhere, Category = "Showcase|Live")
	FVector LiveLook = FVector::ZeroVector;

	/** The hiker's body: set by the scene script, walked by this actor. */
	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<USkeletalMeshComponent> Hiker;

private:
	double TrailY(double X) const;
	bool BuildGround();
	void WaitForNavmesh() const;
	void CreateCells();
	void PlantScatter();
	static bool IsUndergrowth(const UStaticMesh* Mesh);
	void Restart();
	void SpawnCell(int32 Index);
	void FindContent(FNRShowcaseCell& Cell);
	void ReadPoints(FNRShowcaseCell& Cell);
	void HandleStateChanged(UNavReadyCellComponent* Component, ENavReadyCellState NewState);
	void SetGrow(FNRShowcaseCell& Cell, float Grow);
	void UpdateCell(FNRShowcaseCell& Cell);
	void UpdateHiker();
	void UpdateLive(float DeltaSeconds);
	void DrawStatus(UCanvas* Canvas, APlayerController* PlayerController);

	UPROPERTY(VisibleAnywhere, Category = "Showcase")
	TObjectPtr<UCameraComponent> Camera;

	UPROPERTY(Transient)
	TArray<FNRShowcaseCell> Cells;

	/** The project's own graph (NRGraphFactory), with the forest's meshes. One per mode. */
	UPROPERTY(Transient)
	TObjectPtr<UPCGGraph> GraphB0;

	UPROPERTY(Transient)
	TObjectPtr<UPCGGraph> GraphNR;

	double ScheduleTime = 0.0;
	int32 LastCueSerial = MIN_int32;
	bool bStarted = false;
	bool bGroundBuilt = false;
	double WalkSpeed = 140.0;

	// Live take.
	bool bLive = false;
	double LiveTime = 0.0;
	float CycleSeconds = 22.f;
	int32 SwitchCycle = 2;
	float PlantShare = 1.f;
	float TreeShare = 1.f;
	float ForestReach = 0.f;
	bool bUndergrowthShadows = true;
	int32 LiveCycle = -1;
	double LastReadyMs = 0.0;
	FDelegateHandle DrawHandle;
	FDelegateHandle StateHandle;
};
