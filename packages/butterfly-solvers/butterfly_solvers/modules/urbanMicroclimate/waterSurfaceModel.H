/*---------------------------------------------------------------------------*\
  =========                 |
  \\      /  F ield         | OpenFOAM: The Open Source CFD Toolbox
   \\    /   O peration     | Website:  https://openfoam.org
    \\  /    A nd           |
     \\/     M anipulation  |
-------------------------------------------------------------------------------
License
    This file is part of Butterfly Solver.

    Butterfly Solver is free software: you can redistribute it and/or modify it
    under the terms of the GNU General Public License as published by the Free
    Software Foundation, either version 3 of the License, or (at your option)
    any later version.

Class
    Foam::solvers::waterSurfaceModel

Description
    Runtime water-surface controls for Butterfly urban microclimate cases.

SourceFiles
    waterSurfaceModel.C

\*---------------------------------------------------------------------------*/

#ifndef waterSurfaceModel_H
#define waterSurfaceModel_H

#include "DynamicList.H"
#include "IOdictionary.H"
#include "Switch.H"
#include "volFields.H"

namespace Foam
{
namespace solvers
{

class solarLoadMapModel;

class waterSurfaceModel
{
    // Private Data

        //- Mesh that owns the water patches
        const fvMesh& mesh_;

        //- Selected model type from waterSurfaceProperties
        word modelType_;

        //- Boundary patch indices controlled by the model
        DynamicList<label> patchIds_;

        //- Patch target temperatures [K]
        DynamicList<scalar> temperatures_;

        //- Patch target humidity ratios [kg/kg]
        DynamicList<scalar> humidityRatios_;

        //- Representative mixed-layer water depths [m]
        DynamicList<scalar> depths_;

        //- True when the model has at least one active patch
        Switch active_;

        //- Time index of the last mixed-layer heat-storage update
        label lastHeatStorageTimeIndex_;

        //- True after the heat-storage log has been written
        bool heatStorageLogged_;


    // Private Member Functions

        //- Read surface entries and resolve patch names
        void readSurfaces(const dictionary& surfacesDict);

        //- Update mixed-layer water temperatures from mapped shortwave flux
        void updateMixedLayerTemperature(const solarLoadMapModel& solarLoadMap);


public:

    // Constructors

        //- Construct from mesh and constant/waterSurfaceProperties
        waterSurfaceModel(const fvMesh& mesh);

        //- Disallow default bitwise copy construction
        waterSurfaceModel(const waterSurfaceModel&) = delete;


    //- Destructor
    ~waterSurfaceModel();


    // Member Functions

        //- Return true when the model applies a water surface control
        bool active() const;

        //- Return the selected model type
        const word& modelType() const;

        //- Apply water surface temperature controls
        void correct(volScalarField& T, const solarLoadMapModel& solarLoadMap);

        //- Apply water surface humidity controls
        void correctMoisture(volScalarField& w) const;


    // Member Operators

        //- Disallow default bitwise assignment
        void operator=(const waterSurfaceModel&) = delete;
};

} // End namespace solvers
} // End namespace Foam

#endif

// ************************************************************************* //
